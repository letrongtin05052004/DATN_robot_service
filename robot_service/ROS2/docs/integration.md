# Hợp đồng tích hợp MQTT - ROS 2

Tài liệu này là **đề xuất thiết kế**, không phải mô tả endpoint đang tồn tại. Chưa có MQTT bridge executable, ROS action client hoặc Nav2 runtime trong scaffold hiện tại. Xem [../readme.md](../readme.md).

## 1. Topic MQTT đề xuất

| Topic | Publisher | Subscriber | Mục đích |
| --- | --- | --- | --- |
| `robot/navigation/goal` | Backend đã xác thực | Bridge | Gửi một đích đã allowlist |
| `robot/navigation/cancel` | Backend đã xác thực | Bridge | Hủy goal Nav2 đang hoạt động |
| `robot/navigation/status` | Bridge | Backend/tablet qua backend | Trạng thái đã chuẩn hóa |

Tablet không publish trực tiếp vào các topic này hoặc vào ROS motor topic. Backend chịu trách nhiệm authorization trước khi publish command.

## 2. Registry và validation

- `destination_id` chỉ được tra trong registry do người vận hành quản lý. LLM không được gửi tọa độ `x`, `y`, `yaw` tùy ý hoặc tự thêm đích.
- Registry ánh xạ `destination_id` sang `{map_id, frame_id: "map", x, y, yaw}` đã đo; tên phòng không phải tọa độ. Chỉ đích allowlist cho `session_id` hiện hành được chấp nhận.
- Bridge kiểm `version`, kiểu trường, kích thước payload, timestamp, TTL, clock skew, `map_id`, quyền của session và schema trước khi gọi Nav2.
- Ví dụ `ttl_ms: 3000` và future-skew `500 ms` chỉ minh họa validation; chưa được đo hoặc nghiệm thu và không phải giá trị an toàn mặc định.

## 3. Goal command

```json
{
  "version": 1,
  "request_id": "f6f8a2e8-2c90-4c36-b74f-f34fbd06b94e",
  "destination_id": "X03",
  "map_id": "floor1",
  "issued_at": "2026-10-22T12:00:00Z",
  "ttl_ms": 3000,
  "session_id": "6b9a71b2-92f1-4d11-b0b2-0aa5e820fe8e"
}
```

Yêu cầu:

- Mỗi command có `request_id` mới. Bridge ghi cache/replay store để duplicate không tạo action lần hai.
- Goal/cancel dùng QoS 1 và `retain=false`; bridge từ chối ngay mọi incoming packet có retained flag bật.
- Broker PUBACK chỉ chứng minh broker nhận packet, không chứng minh goal được Nav2 chấp nhận hoặc robot đã tới đích.
- Bridge chuyển goal sang action native `nav2_msgs/action/NavigateToPose`; chỉ gửi khi Nav2 lifecycle `ACTIVE`, localization/map hợp lệ, sensor health và các stop-gate cần thiết đã sẵn sàng.

## 4. Cancel command

```json
{
  "version": 1,
  "request_id": "62f6d203-a381-4a64-87e7-8b063a6e317d",
  "target_goal_id": "d2eec8c4-27f2-4f45-a28d-85e9f8033c62",
  "issued_at": "2026-10-22T12:00:05Z",
  "ttl_ms": 3000,
  "session_id": "6b9a71b2-92f1-4d11-b0b2-0aa5e820fe8e"
}
```

- `request_id` định danh riêng command cancel; `target_goal_id` là ID bridge ánh xạ tới UUID native của Nav2 action.
- Cancel chỉ yêu cầu hủy action và theo dõi feedback hữu hạn. Nó không phải hardware emergency stop.
- Stop độc lập tại driver/MCU phải ức chế drive và cần re-arm có chủ đích; không tự restart sau cancel hoặc reconnect.

## 5. Status contract

```json
{
  "version": 1,
  "request_id": "f6f8a2e8-2c90-4c36-b74f-f34fbd06b94e",
  "goal_id": "d2eec8c4-27f2-4f45-a28d-85e9f8033c62",
  "state": "ACCEPTED",
  "reason": "nav2_goal_accepted",
  "timestamp": "2026-10-22T12:00:01Z",
  "map_id": "floor1"
}
```

`state` tối thiểu: `ACCEPTED`, `RUNNING`, `CANCELING`, `SUCCEEDED`, `FAILED`, `CANCELED`, `BUSY`, `REJECTED`. Status phải xuất phát từ native Nav2 action acceptance/feedback/result hoặc lỗi validation rõ ràng; không suy từ broker ACK.

- `ACCEPTED` và `RUNNING` chỉ là trạng thái action.
- `SUCCEEDED` chỉ sau native result thành công trong điều kiện localization/map/sensor health hợp lệ; không phải chứng nhận vật lý rằng robot đã tới nơi.
- Status dùng QoS 1, `retain=false`. Consumer bỏ status stale; cache status cũ không được kích hoạt lại action.
- Mỗi message phải có version, request/goal ID, state, reason, timestamp và map ID để chống lẫn turn hoặc map.

## 6. Một goal và preemption

- Tối đa một goal hoạt động. Command mới khi đang chạy nhận `BUSY` mặc định.
- Không dùng cờ boolean do LLM tự đặt để preempt. Preemption cần authorization riêng, cancel thành công và một goal mới hợp lệ.
- Feedback/result cũ phải bị loại theo `request_id`/`goal_id`; không đổi state của goal hiện hành.

## 7. Restart, replay và mất broker

- Duplicate đã có trong cache phải trả lại status đã biết, không gửi lại Nav2 action.
- Dedup store cần bền vững, hoặc sau restart chỉ nhận command trong một session đã xác thực lại. Không tự resume goal từ MQTT reconnect.
- `request_id` hết TTL bị từ chối. Mọi command sau restart/reconnect cần auth mới và command mới.
- Mất broker hoặc quá deadline: bridge cancel action Nav2 và yêu cầu stop có giới hạn thời gian tới driver/MCU; watchdog độc lập phải được kiểm chứng riêng.
- Không tuyên bố robot đã dừng chỉ vì cancel/status MQTT đã gửi. Chỉ hardware telemetry/stop-gate đã kiểm chứng mới chứng minh điều đó.

## 8. ACL, auth và QoS

- ACL tối thiểu: chỉ backend được publish `robot/navigation/goal` và `robot/navigation/cancel`; chỉ bridge được publish `robot/navigation/status`.
- Bật TLS và user authentication. Không lưu password/API key trong source, ảnh, launch hoặc tài liệu.
- Backend/tablet dùng authorization và session scope; tablet không có quyền trực tiếp vào motor topic.
- `/cmd_vel` không đi qua MQTT. Nav2 Jazzy giữ `enable_stamped_cmd_vel=false` (`geometry_msgs/msg/Twist`) trừ khi toàn chuỗi được cấu hình và kiểm chứng khác.
