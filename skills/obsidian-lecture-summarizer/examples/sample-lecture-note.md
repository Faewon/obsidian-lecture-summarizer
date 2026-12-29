---
title: "Buổi 01: Giới thiệu Kiến trúc Hệ thống (System Design)"
source: https://www.youtube.com/watch?v=dQw4w9WgXcQ
duration: "24:00"
tags:
  - system-design
  - lecture-notes
---

# Buổi 01: Giới thiệu Kiến trúc Hệ thống (System Design)

> **Nguồn:** [YouTube](https://www.youtube.com/watch?v=dQw4w9WgXcQ) | **Thời lượng:** `24:00`

> [!summary] Trọng tâm buổi học (TL;DR)
> - Phân biệt **Mở rộng theo chiều dọc** (*Vertical Scaling*) và **Mở rộng theo chiều ngang** (*Horizontal Scaling*).
> - Vai trò của **Cân bằng tải** (*Load Balancer*) và **Bộ nhớ đệm** (*Cache*) trong việc giảm tải cho cơ sở dữ liệu.
> - Cách đọc chỉ số **Độ trễ** (*Latency*) so với **Thông lượng** (*Throughput*) khi phân tích điểm nghẽn.

## 1. Các chiến lược mở rộng hệ thống

### 1.1 Vertical vs. Horizontal Scaling
- Tại [01:15 – 05:40](https://www.youtube.com/watch?v=dQw4w9WgXcQ&t=75s), giảng viên so sánh hai hướng nâng cấp hạ tầng phổ biến:

| Tiêu chí | Vertical Scaling (Scale Up) | Horizontal Scaling (Scale Out) |
| --- | --- | --- |
| Cơ chế | Tăng CPU / RAM trên 1 máy chủ | Thêm nhiều máy chủ chạy song song |
| Giới hạn | Bị chặn bởi trần phần cứng | Gần như không giới hạn lý thuyết |
| Độ phức tạp | Thấp, ít đổi kiến trúc | Cần `Load Balancer` và đồng bộ trạng thái |

> [!warning] Điểm lỗi đơn (Single Point of Failure)
> Nếu chỉ dùng 1 máy chủ duy nhất theo hướng *Scale Up*, toàn bộ hệ thống sẽ ngừng hoạt động khi máy đó gặp sự cố phần cứng.

### 1.2 Luồng xử lý yêu cầu có Load Balancer & Cache
- Tham khảo [12:30 – 16:10](https://www.youtube.com/watch?v=dQw4w9WgXcQ&t=750s): yêu cầu từ người dùng đi qua **Cân bằng tải** (*Load Balancer*) trước khi chạm tới tầng ứng dụng và kiểm tra **Bộ nhớ đệm** (*Cache*) trước khi truy vấn DB.

```mermaid
flowchart LR
    U["Client (Browser / App)"] --> LB["Load Balancer"]
    LB --> API["App Server Cluster"]
    API --> C["Cache (Redis)"]
    C -->|"Cache Miss"| DB["Primary Database"]
```

> [!tip] Quy tắc thực tế khi dùng Cache
> Luôn đặt **Thời gian hết hạn** (*TTL - Time To Live*) rõ ràng và ưu tiên chiến lược *Cache-Aside* cho dữ liệu đọc nhiều, ghi ít.

## 2. Bài tập thực hành

> [!todo] Checklist tự luyện
> - [ ] Vẽ lại sơ đồ hệ thống có 2 App Server, 1 Redis Cache và 1 Primary DB.
> - [ ] Ghi chú 3 tình huống khiến Cache bị lệch dữ liệu (*Stale Data*).

## Ôn tập nhanh & Câu hỏi phỏng vấn

| Chủ đề | Nội dung cốt lõi | Bẫy phỏng vấn thường gặp |
| --- | --- | --- |
| Scaling | Scale Up tăng cấu hình máy; Scale Out tăng số lượng máy | Quên lưu ý trạng thái phiên (*Session State*) khi Scale Out |
| Latency vs. Throughput | Độ trễ đo thời gian 1 request; thông lượng đo số request/giây | Nhầm lẫn việc tăng thông lượng luôn làm giảm độ trễ |
| Cache | Giảm tải đọc cho DB bằng bộ nhớ RAM | Quên xử lý *Cache Stampede* khi key nóng hết hạn đồng loạt |
