from typing import Literal

from lib.contracts import (contract_columns, contract_primary_key, enum, fixture_valid, logical_type,
                           migration_matches, valid_contract, version)
from lib.types import Approval, Change, CiResult, Contract, Migration, Ownership


def classify_changes(base: Contract, proposed: Contract) -> list[Change]:
    """Nhận hợp đồng ODCS base và candidate đã đọc.
    Trả danh sách Change có trường, dạng thay đổi và mức tương thích.
    Đổi tên được biểu diễn bằng hai thay đổi. Xét cả enum, khóa chính và mô tả.
    Đổi status thành order_status từ 1.4.0 lên 1.5.0 tạo 2 thay đổi phá tương thích.
    kind thuộc REMOVE, ADD, TYPE, REQUIRED, ENUM, DESCRIPTION, CLASSIFICATION, PRIMARY_KEY.
    classification là BREAKING hoặc COMPATIBLE theo docs/CONTRACT_RULES.md.
    Phần cột mất và cột thêm đã cấp sẵn. Cần bổ sung cột chung và khóa chính.

    Khi bị kẹt, xem docs/PSEUDOCODE.md và Ch4 s32–s44, Ch6 s59–s66 và s95.
    """
    old, new = contract_columns(base), contract_columns(proposed)
    changes = []

    for field in sorted(old.keys() - new.keys()):
        changes.append(Change(field, "REMOVE", "BREAKING", old[field]))

    for field in sorted(new.keys() - old.keys()):
        classification = "BREAKING" if new[field].get("required") else "COMPATIBLE"
        changes.append(Change(field, "ADD", classification, after=new[field]))

    # Cột chung: dùng logical_type, enum, required, description, classification.
    for field in sorted(old.keys() & new.keys()):
        before = old[field]
        after = new[field]

        # Logical type
        old_type = logical_type(before)
        new_type = logical_type(after)

        if old_type != new_type:
            classification = (
                "COMPATIBLE"
                if (old_type, new_type) == ("int", "bigint")
                else "BREAKING"
            )

            changes.append(
                Change(field, "TYPE", classification, old_type, new_type)
            )

        # Required
        old_required = before.get("required", False)
        new_required = after.get("required", False)

        if old_required != new_required:
            classification = (
                "BREAKING" if new_required else "COMPATIBLE"
            )

            changes.append(
                Change(
                    field, "REQUIRED", classification,
                    old_required, new_required
                )
            )

        # Enum
        old_enum = enum(before)
        new_enum = enum(after)

        if old_enum != new_enum:
            old_values = set(old_enum or [])
            new_values = set(new_enum or [])

            if not old_values and new_values:
                classification = "BREAKING"
            elif not new_values:
                classification = "COMPATIBLE"
            elif old_values.issubset(new_values):
                classification = "COMPATIBLE"
            else:
                classification = "BREAKING"

            changes.append(
                Change(
                    field, "ENUM", classification,
                    old_enum, new_enum
                )
            )

        # Description
        old_description = before.get("description")
        new_description = after.get("description")

        if old_description != new_description:
            changes.append(
                Change(
                    field, "DESCRIPTION", "COMPATIBLE",
                    old_description, new_description
                )
            )

        # Classification
        old_classification = before.get("classification")
        new_classification = after.get("classification")

        if old_classification != new_classification:
            changes.append(
                Change(
                    field, "CLASSIFICATION", "BREAKING",
                    old_classification, new_classification
                )
            )

    # Khóa chính: so contract_primary_key(base) với contract_primary_key(proposed).
    old_pk = contract_primary_key(base)
    new_pk = contract_primary_key(proposed)

    if old_pk != new_pk:
        changes.append(
            Change(
                "primary_key", "PRIMARY_KEY", "BREAKING",
                old_pk, new_pk
            )
        )

    return changes


def required_bump(changes: list[Change]) -> Literal["major", "minor", "patch"]:
    """Nhận danh sách Change từ phép so hợp đồng.
    Trả major, minor hoặc patch tối thiểu theo thay đổi nghiêm trọng nhất.
    Danh sách rỗng có mức tối thiểu patch.
    Thêm 1 cột optional và sửa 1 mô tả yêu cầu minor, ví dụ 1.4.0 lên 1.5.0.

    Khi bị kẹt, xem docs/PSEUDOCODE.md và Ch4 s32–s44, Ch6 s59–s66 và s95.
    """
    # Breaking changes require a major version bump.
    if any(change.classification == "BREAKING" for change in changes):
        return "major"

    # Compatible structural changes require a minor version bump.
    if any(change.kind != "DESCRIPTION" for change in changes):
        return "minor"

    # Description-only changes or no changes require a patch bump.
    return "patch"


def contract_gate(base: Contract, proposed: Contract, migration: Migration | None,
                  trusted_approvals: list[Approval], ownership: Ownership,
                  rows: list[dict[str, object]]) -> CiResult:
    """Nhận base, candidate, migration tùy chọn, registry phê duyệt tin cậy, ownership và các hàng fixture.
    Trả CiResult(decision, reason, fixture_check, changes). decision là PASS hoặc BLOCK.
    reason theo bảng "Thứ tự quyết định" trong docs/CONTRACT_RULES.md. Hai reason khi PASS là
    COMPATIBLE_CHANGE (không tăng major) và MIGRATION_VERIFIED (tăng major).
    fixture_check là SKIPPED khi chưa chạy fixture, PASS hoặc FAIL khi đã chạy.
    version(contract) trả bộ số (major, minor, patch). migration_matches và fixture_valid
    được cấp sẵn trong lib/contracts.py.
    Kiểm hình dạng và phiên bản trước khi kiểm phê duyệt, migration và fixture. Fixture rỗng không xác nhận migration.
    Đổi cột ở 1.5.0 bị BLOCK. Candidate 2.0.0 cần đủ phê duyệt khớp digest và fixture đạt.

    Khi bị kẹt, xem docs/PSEUDOCODE.md và Ch4 s32–s44, Ch6 s59–s66 và s95.
    """
    if (not valid_contract(base) or not valid_contract(proposed)
            or base.document["id"] != proposed.document["id"]):
        return CiResult("BLOCK", "INVALID_CONTRACT")

    changes = classify_changes(base, proposed)

    old_version = version(base)
    new_version = version(proposed)

    bump = required_bump(changes)
    major_increased = new_version[0] > old_version[0]

    # Breaking changes must increase the major version.
    if bump == "major" and not major_increased:
        return CiResult(
            "BLOCK",
            "BREAKING_REQUIRES_MAJOR",
            "SKIPPED",
            changes
        )

    # Check whether the version satisfies the minimum required bump.
    if bump == "major":
        sufficient_bump = major_increased

    elif bump == "minor":
        sufficient_bump = new_version[:2] > old_version[:2]

    else:
        sufficient_bump = new_version > old_version

    if not sufficient_bump:
        return CiResult(
            "BLOCK",
            "INSUFFICIENT_VERSION_BUMP",
            "SKIPPED",
            changes
        )

    # A major version increase requires consumer approvals and migration.
    if major_increased:
        approved_consumers = {
            approval.consumer_id
            for approval in trusted_approvals
            if approval.to_version == proposed.document["version"]
            and approval.candidate_sha256 == proposed.sha256
        }

        required_consumers = set(ownership.required_consumers)

        if not required_consumers.issubset(approved_consumers):
            return CiResult(
                "BLOCK",
                "MISSING_CONSUMER_APPROVAL",
                "SKIPPED",
                changes
            )

        if migration is None or not migration_matches(
            base, proposed, migration
        ):
            return CiResult(
                "BLOCK",
                "INVALID_MIGRATION",
                "SKIPPED",
                changes
            )

    # Run fixture validation only after all previous checks pass.
    active_migration = migration if major_increased else None

    if not rows or not fixture_valid(
        proposed, rows, active_migration
    ):
        return CiResult(
            "BLOCK",
            "FIXTURE_FAILED",
            "FAIL",
            changes
        )

    # Publish compatible changes or verified major migrations.
    reason = (
        "MIGRATION_VERIFIED"
        if major_increased
        else "COMPATIBLE_CHANGE"
    )

    return CiResult("PASS", reason, "PASS", changes)