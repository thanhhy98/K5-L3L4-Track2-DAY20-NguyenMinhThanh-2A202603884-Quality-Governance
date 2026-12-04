# Phản tư kỹ thuật

| Nội dung | Ghi nhận |
|---|---|
| Một quyết định kỹ thuật đã đổi sau phép kiểm. Ghi tên phép kiểm và thay đổi. | CP4 ban đầu lỗi vì `trace_impact` truy cập thuộc tính `ColumnRef.dataset` không tồn tại. Tôi cập nhật cách dùng định danh cột theo `namespace`, `name` và `field`; sau đó `python3 run.py check CP4` đạt 8/8 test. |
| Một giới hạn còn lại và tình huống ảnh hưởng đến kết quả. | Bộ phát hiện PII dùng biểu thức chính quy cho các định dạng đã định nghĩa; kết quả 78/78 span đúng chỉ phản ánh fixture, không bảo đảm nhận diện mọi cách viết hoặc dữ liệu thực tế. Vì vậy nhãn hợp đồng và projection của view vẫn phải giới hạn dữ liệu ngay cả khi detector không nhận ra giá trị. |
| Mức dùng AI theo RULES, công cụ và phần đã dùng nếu có, cùng cách tự kiểm. | Đã dùng AI assistant using Copilot SDK in VS Code để giải thích yêu cầu và gỡ lỗi CP1–CP3, đồng thời sinh và hoàn thiện mã CP5 trong `starter/governance.py`, `starter/sql/orders_agent.sql` và nhãn trong `contracts/customers.odcs.yaml`. Đã tự kiểm bằng `python3 run.py check CP5`; kết quả 10/10 test đạt. |
