# Emotion design review v2

## Kết quả audit ảnh tablet

Phép đo dùng mask cyan của vùng mặt, loại logo/trạng thái/subtitle. Jaccard chỉ là tín hiệu hỗ trợ; quyết định còn đối chiếu trực quan và cấu hình `FacePose`.

| Cụm | Mức giống ảnh | Giữ | Đề nghị loại pose độc lập |
|---|---:|---|---|
| `REASSURING / SUPPORTIVE / POLITE` | 0.924–0.973 | `REASSURING` | `SUPPORTIVE`, `POLITE` |
| `EMPATHETIC / COMPASSIONATE` | 0.940 | `EMPATHETIC` | `COMPASSIONATE` |
| `SAD / APOLOGETIC` | 0.865, cùng cấu trúc mắt buồn | `SAD` | `APOLOGETIC` |
| `HOPEFUL / INSPIRED` | 0.931 | `HOPEFUL` | `INSPIRED` |
| `ENTHUSIASTIC / IMPRESSED` | 0.934 | `ENTHUSIASTIC` | `IMPRESSED` |
| `RELIEVED / REFLECTIVE` | 0.912 | `RELIEVED` | `REFLECTIVE` |
| `AMUSED / PLAYFUL` | 0.859, cùng một mắt nháy | `PLAYFUL` | `AMUSED` |
| `CELEBRATING / DELIGHTED` | cùng happy arcs + open smile | `CELEBRATING` | `DELIGHTED` |
| `GRATEFUL / APPROVING` | 0.989 | `GRATEFUL` | `APPROVING` |
| `ATTENTIVE / INTERESTED` | 0.880 | `ATTENTIVE` | `INTERESTED` |
| `PROUD / FRIENDLY / DETERMINED` | 0.884–0.916 | `FRIENDLY`, `DETERMINED` | `PROUD` |
| `ENCOURAGING / CONFIDENT` | ảnh gần như cùng họ smile/slit | `ENCOURAGING` | `CONFIDENT` |
| `DEFAULT / NORMAL` | 0.901–0.997 theo frame | `NORMAL` | `DEFAULT` canonical; giữ alias |

`CRYING` được giữ dù gần `SAD`, vì có tear accessory/choreography rõ; cần bắt đúng frame tear trong bộ ảnh regression sau này.

## Quy tắc thiết kế mới

- Mỗi mặt mới phải có ít nhất hai khác biệt mạnh trong: silhouette mắt, miệng, bất đối xứng, phụ kiện, motion.
- Không dùng lại cặp capsule eyes + smile arc trơn cho emotion mới.
- Mọi phụ kiện phải tránh vùng logo, badge kết nối và subtitle.
- Motion là phần nhận diện, nhưng static keyframe vẫn phải phân biệt được.
- Miệng vẫn lip-sync khi nói; cảm xúc được giữ bằng mắt, mày, accessory và motion nền.

## Trạng thái

Chưa implementation. Chờ người dùng duyệt bảng mockup `emotion_catalog_v2_proposal.svg/png`.
