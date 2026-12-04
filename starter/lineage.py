from collections import defaultdict, deque

from lib.runevent import column_lineage_facet, dataset, to_wire
from lib.types import ColumnEdge, ColumnRef, DatasetRef, ImpactResult, RunContext


def reachable(origin: ColumnRef, edges: set[ColumnEdge]) -> dict[ColumnRef, list[ColumnRef]]:
    """Cấp sẵn: duyệt theo chiều rộng, trả {cột tới được: đường đi từ origin}, kể cả origin."""
    neighbors = defaultdict(list)
    for edge in sorted(edges):
        neighbors[edge.source].append(edge.target)
    visited = {origin: [origin]}
    queue = deque([origin])
    while queue:
        node = queue.popleft()
        for child in neighbors[node]:
            if child not in visited:
                visited[child] = visited[node] + [child]
                queue.append(child)
    return visited


def build_run_event(context: RunContext, event_type: str, inputs: list[DatasetRef],
                    outputs: list[DatasetRef], column_edges: list[ColumnEdge]) -> dict:
    """Nhận ngữ cảnh run, loại sự kiện, danh sách dataset vào, ra và cạnh cấp cột.
    Trả đối tượng RunEvent hợp lệ theo schema OpenLineage kèm facet thích hợp.
    FAIL và START không công bố output thành công. Dataset thiếu version bỏ qua facet version.
    Một job thành công có 2 sự kiện chung runId, START và COMPLETE, với input có thể mang delta:14.
    Helper: dataset(ref) hoặc dataset(ref, column_lineage_facet(ref, column_edges)) và
    to_wire(context, event_type, inputs, outputs). dataset tự thêm facet version khi ref.version có giá trị.

    Khi bị kẹt, xem docs/PSEUDOCODE.md và Ch5 s45–s58, Ch7 s75–s77 và s96.
    """
    if event_type not in {"START", "COMPLETE", "FAIL"}:
        raise ValueError("Loại sự kiện lineage chưa được hỗ trợ")

    sources = [dataset(ref) for ref in sorted(inputs)]

    # START và FAIL không công bố output thành công.
    targets = []

    # Chỉ COMPLETE mới gắn output và column lineage facet.
    if event_type == "COMPLETE":
        targets = [
            dataset(
                ref,
                column_lineage_facet(ref, column_edges)
            )
            for ref in sorted(outputs)
        ]

    # Serializer tự xử lý runId, eventTime, producer và schemaURL.
    return to_wire(context, event_type, sources, targets)


def trace_impact(events: list[dict], origin: ColumnRef, run_ids: set[str],
                 expected_edges: set[ColumnEdge]) -> ImpactResult:
    """Nhận RunEvent, cột gốc, tập runId của lô và tập cạnh kỳ vọng.
    Trả ImpactResult(coverage, observed_edges, impacts, paths):
    coverage là chuỗi "n/m"; observed_edges là danh sách ColumnEdge không trùng, đã sắp xếp;
    impacts là {"serving.orders_agent/order_status": "CONFIRMED_IMPACT" hoặc "POSSIBLE_IMPACT"},
    khóa dạng "<dataset>/<field>", không gồm origin; paths cùng khóa, giá trị là list[ColumnRef].
    Hàm reachable ở trên đã cấp phần duyệt đồ thị.
    Bỏ run thiếu terminal thành công. Đồ thị có thể lặp cạnh hoặc có chu trình.
    Quan sát 2 trong 3 cạnh kỳ vọng cho độ phủ 2/3. Đường phụ thuộc cạnh thiếu chỉ có thể là POSSIBLE_IMPACT.

    Khi bị kẹt, xem docs/PSEUDOCODE.md và Ch5 s45–s58, Ch7 s75–s77 và s96.
    """
    runs = defaultdict(list)
    observed_edges: set[ColumnEdge] = set()

    # Chỉ gom các sự kiện thuộc runId của batch hiện tại.
    for event in events:
        run_id = event.get("run", {}).get("runId")

        if run_id in run_ids:
            runs[run_id].append(event)

    # Kiểm tra vòng đời của từng run.
    for run_id in sorted(runs):
        run_events = sorted(
            runs[run_id],
            key=lambda event: event["eventTime"]
        )

        # Mỗi run hợp lệ phải có đúng hai sự kiện.
        if len(run_events) != 2:
            continue

        start, complete = run_events

        # Chỉ chấp nhận START rồi COMPLETE.
        if start.get("eventType") != "START":
            continue

        if complete.get("eventType") != "COMPLETE":
            continue

        # START và COMPLETE phải thuộc cùng một job.
        if start.get("job") != complete.get("job"):
            continue

        # Đọc column lineage từ output của run thành công.
        for output in complete.get("outputs", []):
            target_namespace = output["namespace"]
            target_dataset = output["name"]

            lineage = (
                output.get("facets", {})
                .get("columnLineage", {})
            )

            # Mỗi field của output có thể phụ thuộc nhiều input field.
            for field, details in lineage.get("fields", {}).items():
                target = ColumnRef(
                    target_namespace,
                    target_dataset,
                    field
                )

                for input_field in details.get("inputFields", []):
                    source = ColumnRef(
                        input_field["namespace"],
                        input_field["name"],
                        input_field["field"]
                    )

                    # Dùng set để loại bỏ cạnh trùng lặp.
                    observed_edges.add(
                        ColumnEdge(source, target)
                    )

    # Độ phủ chỉ tính các cạnh kỳ vọng đã được quan sát.
    covered_edges = observed_edges & expected_edges
    coverage = f"{len(covered_edges)}/{len(expected_edges)}"

    # Đường đi xác nhận: chỉ sử dụng cạnh quan sát được.
    confirmed = reachable(origin, observed_edges)

    # Đường đi khả dĩ: bổ sung các cạnh kỳ vọng còn thiếu.
    possible = reachable(
        origin,
        observed_edges | expected_edges
    )

    impacts = {}
    paths = {}

    # Phân loại tất cả cột downstream, không bao gồm origin.
    for column in sorted(possible):
        if column == origin:
            continue

        key = f"{column.name}/{column.field}"

        if column in confirmed:
            impacts[key] = "CONFIRMED_IMPACT"
            paths[key] = confirmed[column]
        else:
            impacts[key] = "POSSIBLE_IMPACT"
            paths[key] = possible[column]

    return ImpactResult(
        coverage,
        sorted(observed_edges),
        impacts,
        paths
    )