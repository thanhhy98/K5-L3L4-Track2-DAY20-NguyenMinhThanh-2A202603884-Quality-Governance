# Báo cáo công bố orders

Trả lời năm câu R7 bằng kết quả của chính lần chạy đã nộp. Mỗi câu 3–6 câu văn, toàn báo cáo tối đa 2 trang. Nêu số đo hoặc ID, đường dẫn và cơ chế tạo kết quả.

Giữ các tiêu đề và viết câu trả lời ngay dưới dòng nguồn số liệu.

## R1 · Chất lượng và đối soát

Trên dữ liệu tích hợp, từng chiều có bao nhiêu đơn vị lỗi và action nào được áp dụng? Rule nào dùng `WARN` thay cho `HOLD`, và điều gì xảy ra nếu đổi mức? Vì sao Gold so theo nhóm? Dẫn chênh lệch O-1042.

Nguồn số liệu: `results/quality.json` (khóa `integration`), `results/integration.json`, `results/gate.json` (`hold.order_diffs`).

Trong `results/quality.json`, Q01 lỗi 32/4.054 và Q02 lỗi 8/2.000 nên đều `HOLD`; Q03 lỗi 9/4.252 và Q04 lỗi 27/4.252 nên `QUARANTINE`; Q05 lỗi 162/4.090 nhưng chỉ `WARN`, còn Q06 lỗi 60/4.252 vẫn `PASS` vì tỷ lệ đạt 98,59% vượt ngưỡng 95%. Q05 là rule cảnh báo thay vì giữ lô; nếu đổi action sang `HOLD`, các bản có khóa lặp sẽ chặn công bố thay vì chỉ phát cảnh báo. Gold đối soát theo nhóm `(cutoff, ngày, vùng, tiền tệ)` để sai lệch giữa các nhóm không bù trừ nhau. Ở ca hold, O-1042 bị tính 480.000 VND thay vì 240.000 VND; tổng nhóm lệch 700.000 so với 460.000 VND và con trỏ vẫn là `gold-prev` (`results/gate.json`).

## R2 · Nguồn đối chứng

Chỉ ra một đơn cụ thể bị Q01 bắt nhưng qua Q04. Vì sao validity chưa đủ để bảo đảm accuracy và hệ thật cần nguồn đối chứng gì?

Nguồn số liệu: `results/quarantine.jsonl` (dòng `rule_id` = `Q01`), `data/integration/order_events.jsonl` (đọc dòng theo `raw_ref`), `data/integration/payments_ledger.csv`.

Ví dụ tại `order_events.jsonl#L817`, Q01 cách ly O-00141, `source_seq=2`: amount trong event là 261.500 VND nhưng ledger ghi 261.000 VND (`results/quarantine.jsonl`, `data/integration/payments_ledger.csv`). Hàng này vẫn qua Q04 vì amount là số nguyên dương và status là `paid`, đều thuộc miền hợp lệ của rule. Validity chỉ kiểm tra hình dạng và miền giá trị; nó không chứng minh rằng giá trị đúng với giao dịch thực tế. Hệ thật cần ledger thanh toán có thẩm quyền, nối theo khóa đơn và sequence nguồn, cùng quy trình xử lý khi thiếu hoặc lệch đối chứng.

## R3 · Hợp đồng và RACI

Giải thích ba kết quả bằng reason trong JUnit. Đề xuất version, thời gian giữ song song hai cột và người duyệt khi đổi `status` sang `order_status`. Ghi một dòng RACI từ ownership, có đúng một A. Nếu làm S2, đối chiếu với datacontract-cli.

Nguồn số liệu: `results/ci/results.xml`, `results/ci/summary.json`, `contracts/ownership.yaml`.

JUnit ghi `minor_rename=BREAKING_REQUIRES_MAJOR`, `major_unapproved=MISSING_CONSUMER_APPROVAL`, và `major_approved=MIGRATION_VERIFIED` với fixture `PASS` (`results/ci/summary.json`, `results/ci/results.xml`). Đổi tên `status` thành `order_status` là breaking, nên đề xuất phát hành `2.0.0` và giữ cả hai cột ít nhất 30 ngày, đồng thời cho đến khi toàn bộ consumer xác nhận đã chuyển. Cần phê duyệt từ `revenue_dashboard`, `cancel_training_set` và `orders_agent`; RACI: `orders_owner=A`, `orders_steward=R`, `platform_custodian=R`, `privacy_officer=C` (`contracts/ownership.yaml`). S2 chưa được chạy nên bài này không khẳng định parity với `datacontract-cli`.

## R4 · Lineage và độ phủ

Nêu run ID thật của `normalize_orders` và đường tới `serving.orders_agent/order_status`. Coverage 2/3 cho phép kết luận gì về view và cần sự kiện nào để xác nhận?

Nguồn số liệu: `results/lineage/deck/events.jsonl`, `results/lineage/deck/impact.json`, `results/lineage/full/impact.json`.

Trong deck, run `normalize_orders` có ID `7924f02e-8cad-5692-bb04-7b3993fccb16`; lineage cột đi từ `bronze.order_events/after.status` qua `silver.orders/status` đến `serving.orders_agent/order_status` (`results/lineage/deck/events.jsonl`). Coverage `2/3` xác nhận tác động từ Bronze xuống Silver và view, nhưng từ `source.orders/status` đến view mới là `POSSIBLE_IMPACT` vì thiếu cạnh nguồn→Bronze. Sự kiện OpenLineage của job ingest với cạnh `source.orders/status` → `bronze.order_events/after.status` xác nhận mắt xích đó. Trong full run, cạnh này có mặt, coverage tăng lên `3/3` (`results/lineage/full/impact.json`).

## R5 · Quyền đọc và lưu giữ

Đối chiếu một allow và một deny theo request ID. Nêu một ca detector báo nhầm hoặc bỏ sót, hoặc ghi rõ kết quả quan sát nếu không có lỗi. Nhãn hợp đồng bảo vệ gì khi detector bỏ sót? Dựa trên Luật 91/2025/QH15 và Nghị định 356/2025/NĐ-CP, trường nào cần bảo vệ, view đáp ứng đến đâu và đề xuất giữ quarantine bao lâu? Dẫn điều khoản theo [LEGAL_NOTES](../docs/LEGAL_NOTES.md).

Nguồn số liệu: `results/audit.jsonl`, `results/access.json`, `results/pii.json` (`errors`), `docs/LEGAL_NOTES.md`.

`req-01` được `ALLOW_REGION` cho NORTH, trả một hàng với email đã che và ghi chú đã thay số điện thoại; `req-03` bị `REGION_DENIED` khi agent NORTH tự yêu cầu SOUTH và không chạy SQL (`results/audit.jsonl`, `results/access.json`). Detector khớp 78 span, không có false positive hay false negative trong fixture (`precision=recall=1.0`, `results/pii.json`), nhưng đây chỉ là bộ mẫu kiểm thử. Hợp đồng gắn `full_name`, `email`, `phone`, `national_id` là `restricted`, `customer_id` và `segment` là `internal`, còn `region` là `public`; nhãn giữ quyền hạn chế kể cả khi detector bỏ sót. View bỏ các trường định danh thô, lọc theo vùng, che email và ghi chú; `order_id` hoặc email đã che vẫn có thể liên kết nên không xem đó là khử nhận dạng. Đề xuất giữ quarantine tối đa 30 ngày cho đối soát/phát lại và xóa sớm khi mục đích kết thúc; Luật 91 Điều 3(2–4), Điều 14(1,3) và Nghị định 356 Điều 9(2)(b–c) yêu cầu giới hạn mục đích, bảo vệ và lưu trong thời gian phù hợp, không ấn định một hạn quarantine chung.
