# 4.4 XÂY DỰNG LƯU ĐỒ GIẢI THUẬT HỆ THỐNG

> **Ghi chú cho người biên tập (xóa khi dán vào Word):**
> - Số hình, bảng, công thức đánh tiếp theo phần trước Mục 4.4 (giả định: Hình 4.33, Bảng 4.18, công thức 4.7). Khi dán vào Word, dùng *Insert Caption* để Word tự đánh lại số.
> - Mỗi khối Mermaid là bản đối chiếu nội dung của lưu đồ. Hình chèn vào luận văn sẽ được xuất từ draw.io ở bước 2.
> - Mọi con số trong mục này đã được đối chiếu với mã nguồn trong repo (xem bảng kiểm chứng ở cuối file).

Mục này trình bày giải thuật của robot theo hướng từ tổng thể đến chi tiết. Trước hết, sơ đồ giải thuật tổng thể xác định bốn phân hệ ① ② ③ ④ và các ràng buộc định lượng mà toàn hệ thống phải đáp ứng. Kế đến, lưu đồ giải thuật toàn hệ thống mô tả trình tự xử lý một yêu cầu, từ lúc khởi động cho đến khi robot phản hồi. Cuối cùng, mỗi phân hệ được phân rã thành các chương trình con. Mỗi chương trình con được trình bày theo cùng một khuôn mẫu: bảng tóm tắt đầu vào – xử lý chính – đầu ra, nguyên lý hoạt động kèm công thức định lượng, và lưu đồ giải thuật.

---

@@ 4.4.1 Sơ đồ giải thuật tổng thể

**[Chèn Hình 4.33. Sơ đồ giải thuật tổng thể của hệ thống robot ADAM]**
*(Hình sơ đồ 4 khung nét đứt ① ② ③ ④ đã chốt.)*

Hệ thống được chia thành bốn phân hệ, tương ứng với bốn khối phần cứng trên sơ đồ khối tổng quan:

- **① Hệ thống điều phối và giám sát trung tâm (máy tính xách tay).** Phân hệ này xử lý hội thoại, lập kế hoạch di chuyển và giám sát toàn hệ thống. Đây là các tác vụ cần nhiều tài nguyên tính toán.
- **② Bộ điều khiển trung tâm (Raspberry Pi 5).** Phân hệ này đặt trên robot, thu nhận dữ liệu từ micro, camera và LiDAR, phát âm thanh ra loa. Đồng thời, ② là lớp bảo vệ an toàn cuối cùng trước khi lệnh chuyển động được gửi xuống ④.
- **③ Giao diện người dùng (máy tính bảng).** Phân hệ này hiển thị khuôn mặt, biểu cảm, phụ đề và nhận thao tác chạm.
- **④ Vi điều khiển và truyền động (ESP32).** Phân hệ này điều khiển vòng kín tốc độ hai bánh xe và gửi dữ liệu phản hồi chuyển động, năng lượng về ②.

Các ràng buộc ở Bảng 4.18 là "đề bài định lượng" cho toàn bộ Mục 4.4. Mỗi chương trình con ở các mục sau đều được thiết kế để đáp ứng một hoặc nhiều dòng trong bảng.

**Bảng 4.18. Ràng buộc thiết kế định lượng của toàn hệ thống**

| Nhóm | Ràng buộc | Giá trị thiết kế | Phân hệ / chương trình con đảm nhận |
|---|---|---|---|
| Chuyển động | Vận tốc dài / vận tốc góc lớn nhất khi dẫn đường | 0,58 m/s / 1,80 rad/s | ① – C2 |
| | Gia tốc dài / gia tốc góc lớn nhất | 0,90 m/s² / 3,2 rad/s² | ① – C2 |
| | Tốc độ lớn nhất của mỗi bánh | 114,6 vòng/phút (12 rad/s) ⇒ 0,61 m/s | ④ – C8 |
| | Sai số vị trí cho phép khi đến đích | 0,06 m | ① – C2 |
| An toàn | Khoảng cách dừng phản xạ trước vật cản (nhả khi xa hơn) | < 0,20 m (nhả > 0,25 m) | ② – C6 |
| | Thời gian mất dữ liệu LiDAR tối đa | 0,5 s | ② – C6 |
| | Thời hạn lệnh chuyển động tại ② (giảm dần / cắt hẳn) | 150 ms / 350 ms | ② – C6 |
| | Thời hạn lệnh tại ④ (dừng mềm / báo lỗi, ngắt bộ dẫn động) | 150 ms / 480 ms | ④ – C8 |
| | Kiểm tra toàn vẹn khung lệnh và khung phản hồi | Mã kiểm tra CRC16 | ② – C6, ④ – C8 |
| Điều khiển | Chu kỳ vòng điều khiển tốc độ bánh xe | 20 ms (50 Hz) | ④ – C8 |
| | Chu kỳ gửi phản hồi chuyển động / năng lượng | 20 ms / 1 s | ④ – C8 |
| Âm thanh | Tần số lấy mẫu; độ dài một khối xử lý | 16 kHz; 512 mẫu (32 ms) | ② – C5 |
| | Thời lượng đoạn nói hợp lệ | 0,20 s – 30 s | ② – C5 |
| Thị giác | Điều kiện kích hoạt tương tác | Độ tin cậy ≥ 0,55; diện tích hộp người ≥ 6 % khung ảnh; duy trì ≥ 0,5 s | ② – C4 |
| Hỏi đáp | Ngưỡng liên quan tối thiểu của tài liệu tra cứu | 0,20 | ① – C1 |
| Giám sát | Thời hạn dữ liệu của vi điều khiển / odometry / LiDAR | 0,6 s / 0,5 s / 1,0 s | ① – C3 |

---

@@ 4.4.2 Lưu đồ giải thuật toàn bộ hệ thống

Lưu đồ giải thuật toàn hệ thống được chia thành hai phần, nối với nhau qua các điểm nối A, B, C. Bản vẽ gốc nằm ở tệp `docs/luu_do_giai_thuat_he_thong.drawio`.

**[Chèn Hình 4.34. Lưu đồ giải thuật toàn bộ hệ thống – Phần 1: Khởi tạo và tiếp nhận]**

**Phần 1** bắt đầu bằng việc khởi tạo bốn phân hệ và kiểm tra kết nối. Nếu hệ thống chưa sẵn sàng, nhóm thiết kế cho hệ thống tự khôi phục và kết nối lại. Khi đã sẵn sàng, các tác vụ nền được khởi chạy song song, gồm thu hình, thu âm và giám sát. Mỗi sự kiện đến được phân loại thành một trong ba loại:
- **Lời nói:** đi qua quản lý phiên và nhận dạng tiếng nói.
- **Thao tác chạm:** chạm khi robot đang nói là yêu cầu ngắt lời; chạm khi robot đang rảnh là đánh thức.
- **Lệnh quản trị hoặc cảnh báo giám sát:** được chuyển thẳng thành yêu cầu dừng/hủy.

Hai loại sau **không đi qua bước nhận dạng tiếng nói**, nhờ đó robot phản ứng ngay lập tức.

**[Chèn Hình 4.35. Lưu đồ giải thuật toàn bộ hệ thống – Phần 2: Xử lý yêu cầu và dẫn đường]**

**Phần 2** rẽ thành ba nhánh: hỏi đáp, dừng/hủy và dẫn đường. Nhánh dẫn đường là một vòng lặp kín đi qua cả ba phân hệ ①, ②, ④:
- ① tính vận tốc mong muốn cho hai bánh.
- ② kiểm tra an toàn trước khi chuyển lệnh.
- ④ điều khiển tốc độ hai bánh và gửi phản hồi encoder, cảm biến quán tính về ② để cập nhật vị trí.

Vòng lặp chỉ kết thúc khi robot đến đích, hoặc khi nhiệm vụ bị hủy hay gặp lỗi nghiêm trọng (quay về điểm nối A).

Các khối chương trình con trong hai lưu đồ trên được trình bày chi tiết ở các mục từ 4.4.3 đến 4.4.6, theo Bảng 4.19.

**Bảng 4.19. Phân rã chương trình con theo phân hệ**

| Phân hệ | Chương trình con | Khối tương ứng trên Hình 4.33 |
|---|---|---|
| ① | C1. Hỏi đáp tri thức | HỎI ĐÁP: Lọc phạm vi → RAG → LLM |
| ① | C2. Dẫn đường tự hành | Tự hành & Bản đồ |
| ① | C3. Giám sát và dừng khẩn cấp | Giám sát & Quản trị |
| ② | C4. Nhận diện người và cảm xúc | Camera AI → Phát hiện người, khuôn mặt |
| ② | C5. Thu âm, tách đoạn và khóa micro khi loa phát | Micro → Lọc nhiễu + VAD; Hàng đợi phát + ACK |
| ② | C6. Kiểm tra an toàn lệnh chuyển động | Kiểm tra lệnh → Đóng gói VEL + CRC16 |
| ③ | C7. Hiển thị biểu cảm, đồng bộ khẩu hình và xử lý thao tác chạm | Biểu cảm / Phụ đề; Đồng bộ khẩu hình; Thao tác chạm |
| ④ | C8. Điều khiển tốc độ hai bánh | Khung ④ |

---

@@ 4.4.3 Phân hệ ①: Hệ thống điều phối và giám sát trung tâm

Trên sơ đồ tổng thể, phân hệ ① gồm ba vùng: hội thoại và quản lý phiên, tự hành và bản đồ, giám sát và quản trị. Quản lý phiên và phân loại yêu cầu đã được thể hiện đầy đủ trong lưu đồ toàn hệ thống (Hình 4.34). Vì vậy, mục này chỉ trình bày ba chương trình con có giải thuật riêng là C1, C2 và C3.

@@# 4.4.3.1 Chương trình con C1 – Hỏi đáp tri thức
*(Khối "HỎI ĐÁP: Lọc phạm vi → RAG → LLM" trên Hình 4.33)*

**Bảng 4.20. Tóm tắt chương trình con hỏi đáp tri thức**

| | |
|---|---|
| **Đầu vào** | Câu hỏi dạng văn bản (từ khối nhận dạng tiếng nói) và ngữ cảnh của phiên trò chuyện. |
| **Xử lý chính** | Kiểm tra phạm vi câu hỏi → tra cứu tài liệu nội bộ của Khoa → đánh giá mức liên quan → soạn câu trả lời → kiểm tra câu trả lời. |
| **Đầu ra** | Câu trả lời dạng văn bản, gửi sang khối tổng hợp giọng nói và phụ đề. |

**Nguyên lý hoạt động.** Chương trình con được tổ chức như một hệ có **hai cổng bảo vệ và một nguồn dữ liệu tham chiếu**.

- **Cổng thứ nhất là bộ lọc phạm vi.** Bộ lọc hoạt động như một công tắc giới hạn hành trình: câu hỏi nằm ngoài lĩnh vực Cơ khí bị chặn ngay, và robot trả lời từ chối một cách lịch sự.
- **Nguồn tham chiếu là kho tài liệu nội bộ của Khoa.** Hệ thống tra cứu đồng thời theo từ khóa và theo ý nghĩa câu. Kỹ thuật này gọi là RAG (*Retrieval-Augmented Generation*), tức là *tra cứu tài liệu trước rồi mới trả lời*. Kết quả tra cứu chỉ được dùng khi điểm liên quan cao nhất đạt ngưỡng:

$$s_{\max} \ge s_{ng},\qquad s_{ng} = 0{,}20 \tag{4.7}$$

Trong đó *s*ₘₐₓ là điểm liên quan đã chuẩn hóa của tài liệu phù hợp nhất. Riêng các câu hỏi về thông tin chính thức của trường (phòng, người, số điện thoại, ...) bắt buộc phải có tài liệu thỏa (4.7). Nếu không có, robot trả lời "chưa có thông tin xác thực" thay vì tự suy đoán.

- **Mô hình ngôn ngữ lớn (LLM, *Large Language Model*) chỉ đóng vai trò bộ soạn câu**, tương tự một cơ cấu chấp hành. Nó diễn đạt nội dung tài liệu thành câu nói tự nhiên, chứ không phải là nguồn dữ liệu.
  - Mô hình mặc định chạy ngay trên máy tính xách tay (Qwen2.5 3B), nên vẫn hoạt động khi mất Internet. Độ dài một câu trả lời được giới hạn ở 384 đơn vị văn bản (token).
  - Khi mô hình cục bộ không đáp ứng, hệ thống chuyển sang dịch vụ dự phòng trên Internet.
- **Cổng thứ hai kiểm tra câu trả lời.** Câu trả lời rỗng, bị cắt giữa chừng, hoặc khẳng định nội dung không có trong tài liệu sẽ được soạn lại ở dạng ngắn gọn, tối đa một lần.

**[Chèn Hình 4.36. Lưu đồ giải thuật chương trình con hỏi đáp tri thức]**

```mermaid
flowchart TD
  S([Bắt đầu]) --> I[/Câu hỏi + ngữ cảnh phiên/]
  I --> P{Thuộc phạm vi<br/>Khoa Cơ khí?}
  P -- Không --> R1[/Trả lời từ chối lịch sự,<br/>giới thiệu phạm vi hỗ trợ/]
  P -- Có --> T["Tra cứu tài liệu nội bộ<br/>theo từ khóa và theo nghĩa"]
  T --> D{"Đủ căn cứ?<br/>s_max ≥ 0,20 hoặc<br/>câu hỏi kiến thức chung"}
  D -- Không --> R2[/Báo chưa có thông tin xác thực,<br/>gợi ý nơi liên hệ/]
  D -- Có --> G["Soạn câu trả lời từ tài liệu<br/>(mô hình cục bộ, có dự phòng)"]
  G --> K{"Câu trả lời hợp lệ?<br/>không rỗng, không bị cắt,<br/>không vượt ngoài tài liệu"}
  K -- Không --> G2["Soạn lại dạng ngắn gọn<br/>(tối đa 1 lần)"] --> O
  K -- Có --> O[/Gửi câu trả lời đến khối<br/>tổng hợp giọng nói và phụ đề/]
  R1 --> E([Kết thúc])
  R2 --> E
  O --> E
```

@@# 4.4.3.2 Chương trình con C2 – Dẫn đường tự hành
*(Vùng "Tự hành & Bản đồ" trên Hình 4.33)*

**Bảng 4.21. Tóm tắt chương trình con dẫn đường tự hành**

| | |
|---|---|
| **Đầu vào** | Tọa độ đích trên bản đồ; dữ liệu quét LiDAR và odometry do ② gửi lên. |
| **Xử lý chính** | Định vị robot trên bản đồ → lập đường đi tránh vật cản → bám đường để tính (*v*\*, *ω*\*) → đổi sang tốc độ góc hai bánh (*ω*\*ₗ, *ω*\*ᵣ). |
| **Đầu ra** | Lệnh tốc độ hai bánh gửi xuống ②; trạng thái nhiệm vụ (đang đi, đã đến, không thể đến). |

**Nguyên lý hoạt động.** Robot dẫn động vi sai, gồm hai bánh chủ động có bán kính *r* = 0,0507 m, đặt cách nhau một khoảng (vết bánh) *b* = 0,399 m. Chương trình con được tổ chức thành ba khâu: định vị, lập đường và bám đường.

**(a) Định vị.** Vị trí của robot được ước lượng bằng hai nguồn kết hợp:
- Phép dự đoán từ chuyển động bánh xe (odometry), do ② tính ở chương trình con C6.
- Phép so khớp lượt quét LiDAR với bản đồ, dùng thuật toán định vị Monte Carlo (AMCL).

Odometry được tính từ góc quay của hai bánh Δφₗ, Δφᵣ (đọc từ encoder), kết hợp với tốc độ góc quanh trục đứng *g*_z đo bởi cảm biến quán tính:

$$\Delta s = \frac{r(\Delta\varphi_l + \Delta\varphi_r)}{2},\qquad
\Delta\theta =
\begin{cases}
\dfrac{(g_{z,k-1} + g_{z,k}) - 2b_g}{2}\,\Delta t & \text{khi cảm biến quán tính hợp lệ}\\[2mm]
\dfrac{r(\Delta\varphi_r - \Delta\varphi_l)}{b} & \text{khi mất dữ liệu cảm biến quán tính}\\[2mm]
0 & \text{khi robot đứng yên} \ge 0{,}5\ \text{s}
\end{cases} \tag{4.8}$$

$$x_k = x_{k-1} + \Delta s\cos\!\left(\theta_{k-1} + \tfrac{\Delta\theta}{2}\right),\quad
y_k = y_{k-1} + \Delta s\sin\!\left(\theta_{k-1} + \tfrac{\Delta\theta}{2}\right),\quad
\theta_k = \theta_{k-1} + \Delta\theta$$

Hai điểm đáng chú ý trong công thức (4.8):
- **Góc quay ưu tiên lấy từ cảm biến quán tính**, vì phép tính bằng encoder bị sai khi bánh xe trượt.
- **Khi robot đứng yên đủ 0,5 s, góc quay được giữ cố định (Δθ = 0)** và độ lệch không *b*_g của cảm biến được hiệu chỉnh lại. Kỹ thuật này gọi là cập nhật vận tốc bằng không (ZUPT), giúp góc hướng không bị trôi dần khi robot đứng chờ.

**(b) Lập đường tránh vật cản.** Bản đồ được chia thành các ô vuông cạnh 0,05 m. Mỗi ô ở gần vật cản được gán một "chi phí" giảm dần theo khoảng cách *d* tới vật cản gần nhất:

$$c(d) =
\begin{cases}
253 & d \le r_{in}\\
252\,e^{-k(d - r_{in})} & r_{in} < d \le R\\
0 & d > R
\end{cases} \tag{4.9}$$

Trong đó:
- *r*ᵢₙ = 0,255 m là bán kính bao thân robot. Ô có *d* ≤ *r*ᵢₙ được coi là chắc chắn va chạm.
- Với bản đồ toàn cục dùng để lập đường: *R* = 1,15 m, *k* = 4,5. Với bản đồ cục bộ dùng khi bám đường: *R* = 0,55 m, *k* = 4,0.

Bộ lập đường tìm đường đi có tổng chi phí nhỏ nhất. Nhờ vậy, đường đi tự nhiên **tránh xa tường và vật cản**, thay vì đi sát mép.

**(c) Bám đường và động học ngược.** Khâu bám đường dùng giải thuật bám điểm nhìn trước có điều tiết (*Regulated Pure Pursuit*). Robot chọn một điểm trên đường đi cách phía trước 0,40–0,85 m (tùy tốc độ) và tính vận tốc dài *v*\*, vận tốc góc *ω*\* để hướng về điểm đó. Vận tốc được tự động giảm khi đi qua khúc cua hoặc khi đến gần vật cản. Sau khi qua khâu làm mượt giới hạn gia tốc (Bảng 4.18), lệnh (*v*\*, *ω*\*) được đổi sang tốc độ góc của từng bánh theo động học ngược của robot dẫn động vi sai:

$$\omega^*_l = \frac{v^* - \omega^*\,b/2}{r},\qquad \omega^*_r = \frac{v^* + \omega^*\,b/2}{r} \tag{4.10}$$

**Kiểm tra tương thích giữa các phân hệ:**
- Với *v*\* = 0,58 m/s, tốc độ bánh là 0,58 / 0,0507 ≈ 11,4 rad/s, nhỏ hơn giới hạn 12 rad/s của ④.
- Khi quay tại chỗ với *ω*\* = 1,80 rad/s, mỗi bánh quay 1,80 × 0,1995 / 0,0507 ≈ 7,1 rad/s.

Như vậy, giới hạn vận tốc ở ① luôn nằm trong khả năng của hệ truyền động ở ④.

Robot được coi là đến đích khi sai số vị trí ≤ 0,06 m. Hướng quay cuối cùng do ② căn chỉnh tại chỗ, sau khi bộ dẫn đường báo đã đến vị trí.

**[Chèn Hình 4.37. Lưu đồ giải thuật chương trình con dẫn đường tự hành]**

```mermaid
flowchart TD
  S([Bắt đầu]) --> I[/Tọa độ đích x*, y*/]
  I --> L["Định vị: odometry (4.8) + so khớp LiDAR với bản đồ"]
  L --> P[["Cập nhật bản đồ chi phí (4.9)<br/>Lập đường đi chi phí nhỏ nhất"]]
  P --> F{Có đường<br/>khả thi?}
  F -- Không --> N[/Báo không thể dẫn đường/] --> E([Kết thúc])
  F -- Có --> T["Bám đường → (v*, ω*)<br/>giảm tốc ở khúc cua, gần vật cản"]
  T --> M["Làm mượt vận tốc theo giới hạn gia tốc"]
  M --> K["Động học ngược (4.10) → (ω*_l, ω*_r)<br/>Gửi xuống ②"]
  K --> H{Bị hủy / lỗi<br/>nghiêm trọng?}
  H -- Có --> N2[/Dừng, báo hủy nhiệm vụ/] --> E
  H -- Không --> D{"Đến đích?<br/>sai số ≤ 0,06 m"}
  D -- Chưa --> L
  D -- Rồi --> Y[/"Yêu cầu ② căn hướng cuối,<br/>báo hoàn thành"/] --> E
```

@@# 4.4.3.3 Chương trình con C3 – Giám sát và dừng khẩn cấp
*(Vùng "Giám sát & Quản trị" trên Hình 4.33)*

**Bảng 4.22. Tóm tắt chương trình con giám sát và dừng khẩn cấp**

| | |
|---|---|
| **Đầu vào** | Thời điểm nhận mẫu mới nhất của từng nguồn dữ liệu (vi điều khiển, odometry, LiDAR, định vị, pin, Raspberry Pi, thị giác, âm thanh, hỏi đáp); lệnh của quản trị viên (dừng khẩn, đặt lại). |
| **Xử lý chính** | Tính "tuổi" dữ liệu của từng nguồn → phân loại Bình thường / Cảnh báo / Quá hạn → áp dụng phản ứng theo cấp sự cố. |
| **Đầu ra** | Bảng trạng thái cho quản trị viên; lệnh khóa chuyển động hoặc dừng khẩn gửi tới C2 và ②. |

**Nguyên lý hoạt động.** Mỗi nguồn dữ liệu được giám sát giống như một tín hiệu "nhịp tim". Tại thời điểm *t*, tuổi dữ liệu của nguồn *i* là *a*ᵢ = *t* − *t*ᵢ, với *t*ᵢ là thời điểm nhận mẫu gần nhất. Trạng thái của nguồn được phân loại theo hai ngưỡng *T*ᵢ^W < *T*ᵢ^S:

$$\text{trạng thái}_i =
\begin{cases}
\text{Bình thường} & a_i \le T_i^{W}\\
\text{Cảnh báo} & T_i^{W} < a_i \le T_i^{S}\\
\text{Quá hạn} & a_i > T_i^{S}\ \text{hoặc chưa có mẫu}
\end{cases} \tag{4.11}$$

Các ngưỡng được chọn theo chu kỳ phát của từng nguồn:

| Nguồn | Vi điều khiển | Odometry | LiDAR | Pin | Thị giác | Hỏi đáp |
|---|---|---|---|---|---|---|
| *T*^W (s) | 0,40 | 0,10 | 0,25 | 2,0 | 1,5 | 2,0 |
| *T*^S (s) | 0,60 | 0,50 | 1,00 | 5,0 | 3,0 | 3,0 |

Riêng nguồn định vị chỉ được xét quá hạn (5 s) khi robot đang chuyển động, vì khi robot đứng yên thì vị trí không cần cập nhật liên tục.

Sự cố được xử lý theo ba cấp (Bảng 4.23). Nguyên tắc thiết kế là **cấp càng cao thì phản ứng càng nằm gần cơ cấu chấp hành**. Nhờ vậy, ngay cả khi mất liên lạc giữa máy tính xách tay và robot, ② và ④ vẫn tự dừng được.

**Bảng 4.23. Phân cấp sự cố và phản ứng thiết kế**

| Cấp | Mức độ | Sự cố tiêu biểu | Phản ứng | Nơi xử lý |
|---|---|---|---|---|
| 1 | Cảnh báo | Một nguồn ở trạng thái Cảnh báo; nguồn thị giác, âm thanh hoặc hỏi đáp Quá hạn | Hiển thị cảnh báo cho quản trị viên, ghi nhật ký; robot vẫn hoạt động | ① |
| 2 | Khóa chuyển động | Vi điều khiển, odometry hoặc LiDAR Quá hạn | Từ chối lệnh chuyển động mới, ép vận tốc về 0 | ① |
| 3 | Khẩn cấp | Quản trị viên nhấn dừng khẩn; vật cản < 0,20 m; mất LiDAR > 0,5 s; lỗi truyền động | Cắt vận tốc tại chỗ và **chốt** trạng thái dừng; chỉ mở lại khi quản trị viên đặt lại và LiDAR an toàn | ② (C6), ④ (C8) |

**[Chèn Hình 4.38. Lưu đồ giải thuật chương trình con giám sát và dừng khẩn cấp]**

```mermaid
flowchart TD
  S([Bắt đầu chu kỳ giám sát]) --> I[/Thời điểm mẫu mới nhất của các nguồn<br/>+ lệnh quản trị viên/]
  I --> Q{Lệnh dừng khẩn?}
  Q -- Có --> X["Gửi dừng khẩn tới ②, chốt trạng thái<br/>(cấp 3)"] --> O
  Q -- Không --> A["Tính tuổi dữ liệu a_i = t − t_i<br/>Phân loại theo (4.11)"]
  A --> M{Vi điều khiển / odometry /<br/>LiDAR quá hạn?}
  M -- Có --> L["Khóa lệnh chuyển động, ép v = 0<br/>(cấp 2)"] --> O
  M -- Không --> W{Có nguồn ở mức<br/>Cảnh báo?}
  W -- Có --> C["Phát cảnh báo, ghi nhật ký<br/>(cấp 1)"] --> O
  W -- Không --> O[/Cập nhật bảng trạng thái<br/>cho quản trị viên/]
  O --> R{Quản trị viên<br/>đặt lại dừng khẩn?}
  R -- Có --> U["Mở chốt (② chỉ mở khi LiDAR an toàn)"] --> S
  R -- Không --> S
```

---

@@ 4.4.4 Phân hệ ②: Bộ điều khiển trung tâm

Phân hệ ② là "tủy sống" của robot. Nó đặt ngay trên robot, nối trực tiếp với cảm biến và vi điều khiển, và làm hai việc:
- **Thu nhận, xử lý sơ bộ dữ liệu cảm biến**, rồi chỉ gửi lên ① những kết quả đã rút gọn.
- **Đóng vai trò lớp an toàn độc lập.** Nhờ vậy, robot vẫn tự bảo vệ được khi mạng Wi-Fi chập chờn.

Riêng LiDAR chỉ cần thu nhận và chuyển tiếp: mỗi lượt quét được quy về 360 ô góc 1°, loại bỏ các điểm gần hơn 0,10 m, rồi gửi lên ① qua mạng. LiDAR không có giải thuật riêng nên không lập lưu đồ. Dữ liệu này được dùng lại ở C6 để kiểm tra vật cản. Mục này trình bày ba chương trình con C4, C5 và C6.

@@# 4.4.4.1 Chương trình con C4 – Nhận diện người và cảm xúc
*(Khối "Camera AI → Phát hiện người, khuôn mặt, danh tính, cảm xúc, cử chỉ" trên Hình 4.33)*

**Bảng 4.24. Tóm tắt chương trình con nhận diện người và cảm xúc**

| | |
|---|---|
| **Đầu vào** | Khung ảnh từ camera và kết quả phát hiện người do camera AI tự tính; trạng thái di chuyển của robot. |
| **Xử lý chính** | Kiểm tra điều kiện kích hoạt → tìm và căn chỉnh khuôn mặt → đánh giá chất lượng ảnh mặt → nhận diện danh tính, phân loại cảm xúc và xác nhận kết quả. |
| **Đầu ra** | Thông tin nhận diện người dùng (có người hay không, vị trí mặt, danh tính, cảm xúc) gửi lên ①. |

**Nguyên lý hoạt động.** Chương trình con hoạt động theo hai tầng, nhằm tiết kiệm tài nguyên tính toán của ②:
- **Tầng 1:** camera AI có bộ xử lý nơ-ron tích hợp, tự phát hiện người với chi phí tính toán gần như bằng không cho ②.
- **Tầng 2:** chỉ khi tầng 1 xác nhận có người *đang đứng trước robot*, ② mới chạy các bước xử lý khuôn mặt tốn tài nguyên hơn.

Mức độ "đứng gần" được đo gián tiếp bằng tỉ lệ diện tích hộp bao người (đã cắt phần nằm ngoài khung ảnh) so với diện tích khung ảnh:

$$\rho = \frac{w_b\,h_b}{W\,H} \tag{4.12}$$

Trong đó *W* × *H* là kích thước khung ảnh và *w*_b × *h*_b là kích thước hộp người. Tương tác được kích hoạt khi đồng thời thỏa ba điều kiện:
- Độ tin cậy phát hiện *p* ≥ 0,55.
- *ρ* ≥ 0,06.
- Hai điều kiện trên duy trì liên tục ≥ 0,5 s.

Sau khi kích hoạt, trạng thái được giữ thêm 1,2 s khi người tạm khuất khỏi khung hình, giống như một rơ-le có thời gian trễ nhả, để tránh bật/tắt liên tục. **Khi robot đang di chuyển, cơ chế kích hoạt bị khóa**, vì ảnh bị rung và người đi ngang qua sẽ gây kích hoạt nhầm.

Ở tầng 2, khuôn mặt được xoay thẳng theo đường nối hai mắt, rồi tính chỉ số chất lượng *Q* ∈ [0, 1] từ kích thước, độ nét, độ sáng và tư thế. Bước phân loại cảm xúc chỉ chạy khi *Q* ≥ 0,38. Một cảm xúc chỉ được công nhận khi xuất hiện **3 lần liên tiếp** với độ tin cậy ≥ 0,30, nhằm chống nhấp nháy nhãn.

> *Đặt hình: không đưa cấu trúc mạng nơ-ron vào đây; xem Chương 2.*

**[Chèn Hình 4.39. Lưu đồ giải thuật chương trình con nhận diện người và cảm xúc]**

```mermaid
flowchart TD
  S([Bắt đầu]) --> I[/Khung ảnh + kết quả phát hiện người/]
  I --> MV{Robot đang<br/>di chuyển?}
  MV -- Có --> CL["Xóa trạng thái kích hoạt"] --> I
  MV -- Không --> B["Chọn hộp người lớn nhất<br/>Tính ρ theo (4.12)"]
  B --> G{"p ≥ 0,55 và ρ ≥ 0,06<br/>liên tục ≥ 0,5 s?"}
  G -- Không --> I
  G -- Có --> F["Tìm, căn chỉnh khuôn mặt<br/>Nhận diện danh tính, tính chất lượng Q"]
  F --> QQ{Q ≥ 0,38?}
  QQ -- Không --> OUT
  QQ -- Có --> EM["Phân loại cảm xúc<br/>Công nhận khi 3 lần liên tiếp, tin cậy ≥ 0,30"]
  EM --> OUT[/Gửi thông tin nhận diện người dùng lên ①/]
  OUT --> I
```

@@# 4.4.4.2 Chương trình con C5 – Thu âm, tách đoạn tiếng nói và khóa micro khi loa phát
*(Các khối "Micro → Lọc nhiễu + VAD → đoạn nói" và "Hàng đợi phát + ACK" trên Hình 4.33)*

**Bảng 4.25. Tóm tắt chương trình con thu âm và tách đoạn tiếng nói**

| | |
|---|---|
| **Đầu vào** | Tín hiệu âm thanh từ micro (16 kHz, khối 512 mẫu); trạng thái phát loa, trạng thái bận của ①; trạng thái di chuyển của robot. |
| **Xử lý chính** | Ước lượng mức ồn nền → so sánh năng lượng từng khối với ngưỡng thích nghi → xác định điểm đầu, điểm cuối đoạn nói → khóa micro khi loa đang phát. |
| **Đầu ra** | Đoạn tiếng nói (tệp âm thanh) gửi lên ①; trạng thái phát (đã nhận, đang phát, xong, lỗi, hủy) gửi lên ①. |

**Nguyên lý hoạt động.** Bộ phát hiện hoạt động tiếng nói (VAD, *Voice Activity Detection*) về bản chất là một **bộ so ngưỡng có ngưỡng tự thích nghi theo tiếng ồn nền**. Đặc trưng được so sánh là giá trị hiệu dụng (RMS) của khối thứ *k* gồm *N* = 512 mẫu:

$$R_k = \sqrt{\frac{1}{N}\sum_{n=0}^{N-1} x_k^2[n]} \tag{4.13}$$

Mức ồn nền *B* được khởi tạo bằng trung vị RMS của 30 khối đầu tiên. Khi không có tiếng nói, *B* được cập nhật với **tốc độ tăng chậm, giảm nhanh**, để tiếng nói không bị "hấp thụ" vào nền. Ngưỡng *T* được tính từ *B*:

$$B \leftarrow
\begin{cases}
B + 0{,}02\,(R_k - B) & R_k > B\\
B - 0{,}05\,(B - R_k) & R_k \le B
\end{cases},\qquad
T = \min\!\big\{\max(\alpha B,\ B + m,\ T_0),\ \max(C,\ B + m)\big\} \tag{4.14}$$

Trong đó (đơn vị theo thang biên độ mẫu 16 bit):
- *α* = 1,65 là hệ số nhân của mức nền.
- *m* = 40 là khoảng cách tối thiểu giữa ngưỡng và nền.
- *T*₀ = 130 là ngưỡng cơ sở.
- *C* = 1200 là mốc trần của ngưỡng.

Khi robot đang di chuyển, tiếng động cơ làm tăng nhiễu nền, nên hệ thống dùng bộ tham số cao hơn: *T*₀ = 280, *m* = 120, và thời lượng tiếng nói tối thiểu 0,40 s.

**Quy tắc tách đoạn:**
- **Điểm đầu đoạn:** 3 khối liên tiếp (≈ 96 ms) vượt ngưỡng và có độ biến thiên năng lượng đặc trưng của tiếng nói. Điều kiện biến thiên giúp loại các nguồn ồn đều như quạt hay động cơ. Khi xác nhận điểm đầu, 0,5 s âm thanh đệm trước đó được ghép vào để không mất âm đầu.
- **Điểm cuối đoạn:** khoảng lặng kéo dài 2,2 s khi đang trò chuyện, hoặc 1,0 s khi đang chờ đánh thức hay đang di chuyển. Đoạn nói có thời lượng tiếng nói dưới 0,20 s bị loại; đoạn dài quá 30 s bị cắt.

**Khóa micro khi loa phát (chống hồi âm).** Hệ thống dùng một micro và chưa có bộ khử tiếng vọng. Vì vậy, nhóm chọn cơ chế **bán song công**: micro bị khóa ngay khi loa bắt đầu phát. Micro chỉ mở lại khi thỏa đồng thời bốn điều kiện:
- Loa đã phát xong.
- Hàng đợi phát rỗng.
- ① đang rảnh.
- Đã qua thời gian chờ tắt dư âm 0,10 s.

Giản đồ thời gian ở Hình 4.40 minh họa cơ chế này.

**[Chèn Hình 4.40. Giản đồ thời gian phối hợp hàng đợi phát, loa và trạng thái micro]**
*(Giữ lại Hình 4.50 của bản cũ, đánh số lại.)*

**[Chèn Hình 4.41. Lưu đồ giải thuật chương trình con thu âm và tách đoạn tiếng nói]**

```mermaid
flowchart TD
  S([Bắt đầu]) --> C0["Hiệu chuẩn mức nền B<br/>(trung vị RMS 30 khối)"]
  C0 --> I[/Đọc 1 khối 512 mẫu (32 ms)/]
  I --> MK{Micro đang mở?<br/>loa không phát, ① rảnh}
  MK -- Không --> I
  MK -- Có --> R["Tính R_k (4.13), ngưỡng T (4.14)"]
  R --> ON{"3 khối liên tiếp R_k > T<br/>và có biến thiên?"}
  ON -- Không --> UB["Cập nhật mức nền B"] --> I
  ON -- Có --> REC["Ghép 0,5 s đệm trước<br/>Bắt đầu ghi đoạn"]
  REC --> END{"Lặng ≥ 2,2 s (1,0 s khi chờ / di chuyển)<br/>hoặc đủ 30 s?"}
  END -- Chưa --> REC
  END -- Rồi --> LEN{Tiếng nói ≥ 0,20 s?}
  LEN -- Không --> DROP["Bỏ đoạn"] --> I
  LEN -- Có --> OUT[/Gửi đoạn tiếng nói lên ①/] --> I
```

@@# 4.4.4.3 Chương trình con C6 – Kiểm tra an toàn lệnh chuyển động
*(Các khối "Kiểm tra lệnh" và "Đóng gói VEL + CRC16" trên Hình 4.33)*

**Bảng 4.26. Tóm tắt chương trình con kiểm tra an toàn lệnh chuyển động**

| | |
|---|---|
| **Đầu vào** | Lệnh tốc độ hai bánh (*ω*\*ₗ, *ω*\*ᵣ) từ ①; lượt quét LiDAR; lệnh dừng khẩn và lệnh đặt lại từ quản trị viên. |
| **Xử lý chính** | Kiểm tra độ tươi dữ liệu LiDAR → kiểm tra vật cản cận kề → kiểm tra thời hạn lệnh → giảm dần hoặc cắt lệnh → đóng gói kèm mã kiểm tra. |
| **Đầu ra** | Lệnh tốc độ đã kiểm duyệt kèm mã CRC16, gửi xuống ④; tín hiệu dừng khẩn tức thời khi có sự cố. |

**Nguyên lý hoạt động.** Đây là **lớp an toàn đặt gần cơ cấu chấp hành nhất mà vẫn còn "nhìn" thấy môi trường**. Lớp này hoạt động độc lập với ①, gồm ba cơ chế bảo vệ:

1. **Dừng phản xạ khi có vật cản cận kề.** Gọi *d*ₘᵢₙ là khoảng cách nhỏ nhất trong lượt quét LiDAR (đã loại các điểm thuộc thân robot). Khi *d*ₘᵢₙ < 0,20 m, ② lập tức gửi tín hiệu dừng khẩn xuống ④ và chốt trạng thái dừng. Chốt chỉ được nhả khi *d*ₘᵢₙ > 0,25 m liên tục ít nhất 0,30 s.
   - Hai ngưỡng 0,20 m và 0,25 m tạo một **vùng trễ 0,05 m**, giống công tắc có trễ, để tránh robot dừng – chạy liên tục khi vật cản nằm đúng ngưỡng.
   - Ngưỡng 0,20 m được đặt nhỏ hơn hẳn vùng chi phí cao của bản đồ cục bộ (0,55 m, C2). Như vậy, phản xạ này chỉ là lớp **dự phòng cuối cùng** khi bộ dẫn đường không kịp phản ứng.
2. **Dừng khi mất "mắt".** Nếu quá 0,5 s không nhận được lượt quét LiDAR mới, robot bị coi là "mù" và dừng khẩn. Với chu kỳ quét khoảng 0,14 s của LiDAR, 0,5 s tương ứng với khoảng 3 lượt quét liên tiếp bị mất, nên không gây dừng nhầm do một lượt quét trễ.
3. **Giới hạn thời hạn của lệnh (watchdog).** Gọi Δ*t* là thời gian kể từ lệnh gần nhất nhận được từ ①. Lệnh gửi xuống ④ được nhân với hệ số:

$$k(\Delta t) =
\begin{cases}
1 & \Delta t \le 0{,}15\ \text{s}\\[1mm]
\dfrac{0{,}35 - \Delta t}{0{,}35 - 0{,}15} & 0{,}15 < \Delta t < 0{,}35\ \text{s}\\[2mm]
0 & \Delta t \ge 0{,}35\ \text{s}
\end{cases},\qquad
\omega_{gửi} = k(\Delta t)\,\omega^* \tag{4.15}$$

Nhờ hệ số này, robot **giảm tốc tuyến tính về 0 trong 0,2 s** thay vì phanh gấp khi mạng chập chờn. Cách làm này tránh cho robot cao, nhẹ bị chúi hoặc lật về phía trước.

Lệnh cuối cùng được đóng gói kèm mã kiểm tra CRC16, để ④ loại bỏ khung bị nhiễu trên đường truyền. Trạng thái dừng do quản trị viên kích hoạt cũng được chốt và chỉ mở lại khi có lệnh đặt lại.

**[Chèn Hình 4.42. Lưu đồ giải thuật chương trình con kiểm tra an toàn lệnh chuyển động]**

```mermaid
flowchart TD
  S([Bắt đầu chu kỳ]) --> I[/Lệnh ω*_l, ω*_r từ ①<br/>+ lượt quét LiDAR/]
  I --> LD{Mất LiDAR<br/>> 0,5 s?}
  LD -- Có --> ES["Gửi dừng khẩn xuống ④<br/>Chốt trạng thái dừng"]
  LD -- Không --> OB{d_min < 0,20 m?}
  OB -- Có --> ES
  OB -- Không --> LT{"Đang chốt dừng?<br/>(dừng khẩn hoặc chưa nhả:<br/>d_min > 0,25 m trong 0,30 s)"}
  ES --> Z["ω gửi = 0"]
  LT -- Có --> Z
  LT -- Không --> WD["Tính Δt từ lệnh gần nhất<br/>Hệ số k(Δt) theo (4.15)"]
  WD --> K["ω gửi = k(Δt) · ω*"]
  K --> P[/Đóng gói lệnh + CRC16, gửi xuống ④/]
  Z --> P
  P --> S
```

---

@@ 4.4.5 Phân hệ ③: Giao diện người dùng

Phân hệ ③ là "gương mặt" của robot. Nó biến các thông tin trạng thái nhận từ ① thành biểu cảm khuôn mặt và phụ đề mà người dùng nhìn thấy, đồng thời nhận thao tác chạm. Phân hệ chỉ có một chương trình con là C7.

@@# 4.4.5.1 Chương trình con C7 – Hiển thị biểu cảm, đồng bộ khẩu hình và xử lý thao tác chạm
*(Các khối "Biểu cảm / Phụ đề", "Đồng bộ khẩu hình & hướng nhìn" và "Thao tác chạm" trên Hình 4.33)*

**Bảng 4.27. Tóm tắt chương trình con hiển thị và xử lý thao tác chạm**

| | |
|---|---|
| **Đầu vào** | Biểu cảm và thông tin hiển thị từ ①: trạng thái hoạt động, cảm xúc, hướng nhìn, phụ đề kèm mốc thời gian từng từ và hình miệng, sự kiện bắt đầu/kết thúc phát; thao tác chạm của người dùng. |
| **Xử lý chính** | Chuyển biểu cảm mượt giữa các trạng thái → đồng bộ phụ đề và hình miệng theo thời gian phát → diễn giải thao tác chạm theo ngữ cảnh. |
| **Đầu ra** | Hình ảnh khuôn mặt, phụ đề hiển thị cho người dùng; yêu cầu đánh thức hoặc ngắt lời gửi về ①. |

**Nguyên lý hoạt động.**

- **Biểu cảm.** Khuôn mặt được mô tả bằng một tập tham số hình học (độ mở mắt, độ cong lông mày, độ mở miệng, hướng nhìn). Mỗi lần nhận cảm xúc mới, các tham số được nội suy dần từ giá trị cũ sang giá trị mới thay vì nhảy bậc, giống khâu làm mượt quỹ đạo trong điều khiển chuyển động. Khi không có tương tác, ③ tự tạo các hành vi chớp mắt, liếc mắt để khuôn mặt luôn "sống".
- **Đồng bộ khẩu hình và phụ đề.** Bên cạnh âm thanh, khối tổng hợp giọng nói ở ① còn tạo ra mốc thời gian τᵢ của từng từ và từng hình miệng trong câu. Khi nhận sự kiện bắt đầu phát (có được nhờ xác nhận phát của ②, C5), ③ lưu thời điểm *t*₀. Sau đó, ở mỗi khung hình:

$$\text{từ thứ } i \text{ được hiển thị} \iff t - t_0 \ge \tau_i \tag{4.16}$$

Hình miệng được chọn theo cùng trục thời gian đó. Nhờ dùng chung một mốc *t*₀, phụ đề và khẩu hình **khớp với âm thanh phát ra từ loa** chứ không phụ thuộc vào thời điểm dữ liệu đến ③. Khi nhận sự kiện kết thúc phát, miệng đóng lại và phụ đề hiện đủ.

- **Thao tác chạm.** Một cú chạm được hiểu theo ngữ cảnh:
  - Robot **đang nói** → yêu cầu **ngắt lời**. Ngay tại chỗ, ③ dừng phụ đề, đóng miệng và chuyển sang trạng thái lắng nghe mà không chờ ① phản hồi.
  - Robot **đang rảnh** → yêu cầu **đánh thức**.

**[Chèn Hình 4.43. Lưu đồ giải thuật chương trình con hiển thị biểu cảm, đồng bộ khẩu hình và xử lý thao tác chạm]**

```mermaid
flowchart TD
  S([Bắt đầu]) --> I[/Sự kiện từ ① hoặc thao tác chạm/]
  I --> T{Loại sự kiện?}
  T -- Thao tác chạm --> SP{Robot đang nói?}
  SP -- Có --> ST["Dừng phụ đề, đóng miệng,<br/>chuyển trạng thái lắng nghe"] --> O1[/Gửi yêu cầu ngắt lời về ①/]
  SP -- Không --> O2[/Gửi yêu cầu đánh thức về ①/]
  T -- Trạng thái / cảm xúc --> EM["Nội suy tham số khuôn mặt<br/>sang biểu cảm mới"]
  T -- Bắt đầu phát --> PL["Lưu t0; hiện từ thứ i khi t − t0 ≥ τ_i (4.16)<br/>Chọn hình miệng theo mốc thời gian"]
  T -- Kết thúc phát --> EN["Đóng miệng, hiện đủ phụ đề"]
  EM --> R["Kết xuất khuôn mặt + phụ đề"]
  PL --> R
  EN --> R
  O1 --> R
  O2 --> R
  R --> I
```

---

@@ 4.4.6 Phân hệ ④: Vi điều khiển và truyền động

Phân hệ ④ là tầng điều khiển cấp thấp. Nó nhận lệnh tốc độ góc của hai bánh từ ②, điều khiển vòng kín tốc độ từng bánh, và gửi dữ liệu phản hồi chuyển động cùng dữ liệu năng lượng về ②.
- Cảm biến quán tính **không tham gia vòng điều khiển tốc độ bánh** ở chế độ vận hành này. Vi điều khiển chỉ đọc tốc độ góc *g*_z rồi gửi lên để ② tính odometry (4.8).
- Điện áp nguồn được đo qua bộ chia áp tỉ lệ 1 : 11 và quy đổi sang phần trăm dung lượng: 19,8 V ứng với 0 %, 24,2 V ứng với 100 % (bộ pin 6 cell Li-ion).

@@# 4.4.6.1 Chương trình con C8 – Điều khiển tốc độ hai bánh
*(Khung ④ trên Hình 4.33)*

**Bảng 4.28. Tóm tắt chương trình con điều khiển tốc độ hai bánh**

| | |
|---|---|
| **Đầu vào** | Khung lệnh tốc độ góc hai bánh (*ω*\*ₗ, *ω*\*ᵣ) kèm CRC16 từ ②; xung encoder hai bánh; tín hiệu dừng khẩn từ ②. |
| **Xử lý chính** | Kiểm tra CRC16 và thời hạn lệnh → định hình tốc độ đặt (giới hạn gia tốc, độ giật) → bộ điều khiển PI + bù thuận + chống bão hòa tích phân → giới hạn tín hiệu PWM → phát hiện lỗi. |
| **Đầu ra** | Tín hiệu PWM và chiều quay (DIR) cho bộ dẫn động 1, 2; khung phản hồi chuyển động mỗi 20 ms (số xung, tốc độ bánh, *g*_z, trạng thái, mã lỗi); khung năng lượng mỗi 1 s. |

**Nguyên lý hoạt động.**

**(a) Kiểm tra lệnh.** Khung lệnh sai mã CRC16 bị loại bỏ. Lệnh vượt tốc độ lớn nhất của bánh (114,6 vòng/phút) được **thu nhỏ đồng thời cả hai bánh theo cùng tỉ lệ**. Cách làm này giữ nguyên tỉ số *ω*ₗ / *ω*ᵣ, tức là giữ nguyên bán kính cong của quỹ đạo robot. Lệnh có trị tuyệt đối dưới 1,9 vòng/phút được coi là 0, để loại dao động quanh điểm dừng.

**(b) Định hình tốc độ đặt.** Tốc độ đặt của mỗi bánh không được đưa thẳng vào bộ điều khiển. Nó đi qua một khâu định hình có giới hạn gia tốc *A* = 320 vòng/phút/s và giới hạn độ giật *J* = 1500 vòng/phút/s². Kết quả là tốc độ đặt đã làm mượt *ω*ʳᵉᶠ, giúp robot khởi hành và dừng êm, không giật.

**(c) Bộ điều khiển PI + bù thuận + chống bão hòa tích phân.** Chu kỳ điều khiển là *T*ₛ = 20 ms. Sai lệch tốc độ là *e*ₖ = *ω*ʳᵉᶠₖ − *ω*ₖ, trong đó *ω*ₖ là tốc độ đo được từ encoder. Tín hiệu điều khiển được tính theo:

$$\begin{aligned}
u_{ff,k} &= a\,\omega^{ref}_k + c_0 \quad(\text{bù thuận, giới hạn trong } [0,\ u_{\max}])\\
I_k &= I_{k-1} + T_s\big[K_i\,e_k + K_{aw}\,(u_{k-1} - v_{k-1})\big]\\
v_k &= K_p\,e_k + I_k + u_{ff,k}\\
u^*_k &= \mathrm{sat}_{[0,\ u_{\max}]}(v_k),\qquad
u_k = u_{k-1} + \mathrm{sat}_{[-\Delta u,\ \Delta u]}\big(u^*_k - u_{k-1}\big)
\end{aligned} \tag{4.17}$$

Ý nghĩa của từng thành phần:
- **Khâu bù thuận** *u*_ff cung cấp sẵn mức PWM cần thiết để duy trì tốc độ đặt, lấy từ đặc tính tĩnh của động cơ đã đo thực nghiệm. Nhờ đó, khâu PI chỉ cần bù phần sai lệch nhỏ còn lại.
- **Khâu chống bão hòa tích phân** dùng hiệu số giữa PWM thực xuất *u* và PWM tính toán *v* (trước khi bị giới hạn) để kéo phần tích phân về. Nhờ vậy, tốc độ không bị vọt lố khi động cơ vừa thoát khỏi trạng thái bão hòa.
- PWM được giới hạn ở *u*ₘₐₓ = 470 đơn vị đếm, và chỉ được thay đổi tối đa Δ*u* = 27 đơn vị mỗi chu kỳ để bảo vệ bộ dẫn động. Chiều quay được xuất riêng qua chân DIR.

Hệ số dải tốc độ thấp được cho ở Bảng 4.29. Khi tốc độ robot tăng từ 0,30 lên 0,40 m/s, hệ số được chuyển mượt sang bộ hệ số dải cao (chi tiết ở Chương 5).

**Bảng 4.29. Hệ số bộ điều khiển (dải tốc độ thấp)**

| Bánh | *K*_p | *K*_i | *K*_aw | *a* (PWM/vòng/phút) | *c*₀ (PWM) |
|---|---|---|---|---|---|
| 1 | 3,24 | 1,20 | 0,50 | 3,13 | 45,90 |
| 2 | 3,33 | 0,40 | 0,50 | 3,2473 | 58,1475 |

**(d) Thời hạn lệnh và phát hiện lỗi.** Thời hạn lệnh được kiểm tra ở hai mức:
- Quá **150 ms** không nhận được lệnh mới: tốc độ đặt được đưa về 0 qua khâu định hình, tức là dừng mềm.
- Quá **480 ms**: một bộ định thời độc lập, quét mỗi 10 ms, chuyển hệ thống sang trạng thái lỗi và **ngắt chân cho phép của bộ dẫn động**.

Tín hiệu dừng khẩn từ ② (C6) được xử lý ngay khi nhận, không chờ đến chu kỳ điều khiển kế tiếp. Các lỗi khác được phát hiện theo Bảng 4.30. Khi có lỗi, bộ dẫn động bị ngắt, và chỉ được xóa lỗi bằng lệnh xóa lỗi tường minh.

**Bảng 4.30. Các lỗi truyền động được phát hiện tại vi điều khiển**

| Lỗi | Điều kiện phát hiện | Ý nghĩa vật lý |
|---|---|---|
| Mất lệnh | Quá 480 ms không có lệnh | Mất liên lạc với ② |
| Kẹt bánh 1 / 2 | Tốc độ đặt > 5 vòng/phút, PWM > 40 nhưng tốc độ đo < 1 vòng/phút trong 800 ms | Bánh bị chèn, kẹt cơ khí hoặc đứt dây động cơ |
| Sai chiều | PWM > 40 nhưng bánh quay ngược chiều lệnh (< −3 vòng/phút) | Đấu ngược động cơ hoặc encoder |
| Đảo chiều bất thường | Bánh không dừng hẳn được để đảo chiều trong thời hạn cho phép (tối đa 4 s) | Quán tính hoặc tải bất thường |
| Mất xung encoder | Cả hai encoder không có xung trong 300 ms khi đang chạy | Hỏng encoder hoặc dây tín hiệu |
| Lỗi bộ định thời / cấu hình | Bộ định thời an toàn không chạy; tham số ngoài giới hạn | Lỗi phần mềm nhúng |

**[Chèn Hình 4.44. Sơ đồ khối vòng điều khiển kín tốc độ mỗi bánh]**
*(Giữ lại Hình 4.68 của bản cũ. Chỉ giữ nhánh chế độ bám vận tốc liên tục, ghi rõ PI + FF, không ghi PID.)*

**[Chèn Hình 4.45. Lưu đồ giải thuật chương trình con điều khiển tốc độ hai bánh]**

```mermaid
flowchart TD
  S([Bắt đầu]) --> IN["Khởi tạo: ngắt bộ dẫn động, nạp hệ số"]
  IN --> RX[/Nhận khung lệnh từ ②/]
  RX --> CRC{CRC16 đúng?}
  CRC -- Không --> RX
  CRC -- Có --> UPD["Cập nhật ω*, ghi thời điểm nhận<br/>Thu nhỏ đồng tỉ lệ nếu vượt 114,6 vòng/phút"]
  UPD --> WD{Thời gian từ lệnh cuối?}
  WD -- "> 480 ms" --> FT["Trạng thái LỖI<br/>Ngắt bộ dẫn động"]
  WD -- "150–480 ms" --> Z["Tốc độ đặt = 0 (dừng mềm)"] --> SH
  WD -- "≤ 150 ms" --> SH["Định hình ω_ref<br/>(A = 320 vòng/phút/s, J = 1500 vòng/phút/s²)"]
  SH --> PI["Đọc encoder → ω đo<br/>PI + FF + chống bão hòa (4.17)"]
  PI --> ER{Phát hiện lỗi?<br/>Bảng 4.30}
  ER -- Có --> FT
  ER -- Không --> OUT[/Xuất PWM, DIR tới bộ dẫn động 1, 2/]
  OUT --> TX[/Gửi phản hồi mỗi 20 ms, năng lượng mỗi 1 s/]
  FT --> TX
  TX --> RX
```

---

@@ Ghi chú chuyển nội dung sang Chương 2 và Chương 5

*(Phần dành cho người biên tập, không đưa vào luận văn.)*

**Chuyển sang Chương 2 – Cơ sở lý thuyết** (nếu Chương 2 chưa có thì bổ sung; nếu đã có thì chỉ ghi "xem Mục 2.x" trong Chương 4):
- Nguyên lý mô hình phát hiện đối tượng SSD MobileNetV2 FPN-Lite (Hình 4.35, 4.36 cũ).
- Chuỗi mô hình MediaPipe Face Landmarker, 478 điểm mốc (Hình 4.38, 4.40 cũ); cấu trúc mạng CNN phân loại cảm xúc (Hình 4.41 cũ).
- Nguyên lý SLAM đồ thị, khớp quét và đóng vòng (Hình 4.64 cũ); thuật toán tìm đường A\*/Dijkstra; nguyên lý Pure Pursuit.
- Khái niệm RAG, mô hình ngôn ngữ lớn; nguyên lý VAD theo năng lượng; nguyên lý đo khoảng cách tam giác laser của LiDAR (Hình 4.53 cũ).

**Chuyển sang Chương 5 – Chương trình điều khiển:**
- Sơ đồ tổ chức luồng phần mềm: Hình 4.34, 4.39, 4.43, 4.45, 4.49, 4.54, 4.55, 4.57, 4.58, 4.59, 4.63, 4.65, 4.67 và 4.74 cũ (giữ tối đa 3–4 hình tiêu biểu).
- Bảng chỉ số chất lượng ảnh mặt (Bảng 4.19 cũ, công thức 4.8, 4.9 cũ); bảng tham số VAD (Bảng 4.20 cũ); bảng trạng thái xác nhận phát (Bảng 4.22 cũ); bảng tầng dữ liệu LiDAR (Bảng 4.23 cũ); bảng nhóm dữ liệu hiển thị (Bảng 4.24 cũ, **sửa lại: thao tác chạm gồm cả đánh thức và ngắt lời**); Bảng 4.25 cũ.
- Định dạng kênh truyền: MQTT, TCP, WebSocket, UART; cấu trúc khung lệnh và khung phản hồi; mã định danh gói tin.
- Hệ số dải tốc độ cao của bộ điều khiển và cách chuyển hệ số; các chế độ chạy thử nghiệm của vi điều khiển (chạy theo quãng đường, quay theo thời gian); hiệu chuẩn cảm biến quán tính.
- Phân quyền Quan sát / Vận hành, cô lập chế độ lái tay – tự hành (Hình 4.75 cũ), nhật ký kiểm toán.

**Bỏ hẳn:**
- Hình 4.46, 4.47, 4.60 cũ (giản đồ thời gian trùng ý với Hình 4.40 mới).
- Các cặp lưu đồ tách theo luồng (4.51/4.52, 4.56/4.57, 4.61/4.62, 4.69/4.70, 4.72/4.73, 4.76/4.77) đã được gộp vào C1–C8.

@@ Bảng kiểm chứng thông số với mã nguồn

*(Phần dành cho người biên tập, không đưa vào luận văn.)*

| Thông số | Giá trị | Nguồn trong repo |
|---|---|---|
| *r*, *b* | 0,0507 m; 0,399 m | `ROS2/scripts/adam_spine_bridge.py:485–486`, `adam_spine/adam_spine.py:739–740` |
| Động học ngược | (4.10) | `adam_spine_bridge.py:527–528` |
| Odometry, ZUPT 0,5 s, ngưỡng 0,02 rad/s, hệ số 0,02 | (4.8) | `adam_spine/adam_spine.py:730–885` |
| Giới hạn vận tốc, gia tốc; 0,06 m; RPP nhìn trước 0,40–0,85 m | Bảng 4.18 | `ROS2/src/adam_bringup/config/real/nav2_real_params.yaml` |
| Giãn nở: *r*ᵢₙ 0,255; *R* 0,55 / 1,15; *k* 4,0 / 4,5; ô 0,05 m | (4.9) | `nav2_real_params.yaml:141–148, 213–215` |
| Ngưỡng liên quan 0,20; mô hình qwen2.5:3b; 384 token | C1 | `AI ADAM/src/config.py:37, 38, 75` |
| Ngưỡng quá hạn dữ liệu | (4.11) | `cdt14_dashboard/config.py:19–43`, `state.py:167–184` |
| Kích hoạt thị giác 0,55 / 0,06 / 0,5 s / 1,2 s; khóa khi di chuyển | (4.12) | `Computer_vision_1/emotion_detection.py:86–89`, `imx500_gating.py` |
| Chất lượng 0,38; cảm xúc 3 lần, 0,30 | C4 | `emotion_detection.py:64–72` |
| VAD: 16 kHz, 512 mẫu; *T*₀ 130, *α* 1,65, *m* 40, *C* 1200; 0,02 / 0,05; 3 khối; 0,5 s; 2,2 / 1,0 s; 0,20 / 30 s; khi di chuyển 280 / 120 / 0,40 s | (4.13), (4.14) | `Audio_service/config.py:34–77`, `audio_hardware.py:60–110, 1495–1510` |
| Mở lại micro sau 0,10 s; chế độ bán song công mặc định | C5 | `Audio_service/config.py:134, 147`, `main.py:470–492` |
| Vật cản 0,20 / 0,25 m, giữ 0,30 s; LiDAR 0,50 s; watchdog 0,150 / 0,350 s | (4.15) | `adam_spine/adam_spine.py:1029–1045, 2040–2095, 2296–2310` |
| Chu kỳ 20 ms; bộ định thời 10 ms; 480 ms; 150 ms; vùng chết 1,9 vòng/phút | C8 | `firmware_esp32/esp32_dual_motor_firmware.ino:50–56, 360, 371`, `dual_v2_core.h:44–49, 540` |
| PI + FF + chống bão hòa | (4.17) | `firmware_esp32/pi_aw_controller.h:280–370`, `dual_v2_core.h:1005–1025` |
| Hệ số, 114,592 vòng/phút, PWM 470, Δ*u* 27, *A* 320, *J* 1500, chuyển hệ số 0,30–0,40 m/s | Bảng 4.29 | `firmware_config.h`, `dual_v2_core.h:454–458` |
| Điều kiện lỗi kẹt / sai chiều / mất xung | Bảng 4.30 | `dual_v2_core.h:1031–1042, 1288` |
| Pin 19,8–24,2 V; chia áp 11 | 4.4.6 | `firmware_config.h` (`battery_config`) |

**Điểm cần người dùng xác nhận trước khi chốt:**
1. **Bán kính bánh không thống nhất.** Firmware khai báo đường kính 0,100 m và vết bánh 0,400 m. Tầng Pi và cầu nối dùng *r* = 0,0507 m, *b* = 0,399 m (giá trị đã hiệu chuẩn). Ở chế độ lệnh vận tốc, vi điều khiển nhận trực tiếp rad/s nên không dùng hình học của firmware. Bản nháp này lấy giá trị đã hiệu chuẩn. Nên ghi chú điều này ở Chương 5.
2. **Hành vi sau khi soạn lại câu trả lời.** C1 ghi "soạn lại tối đa 1 lần", theo đúng bình luận trong `assistant.py`. Nếu lần soạn lại vẫn không đạt, nên kiểm tra lại code để biết hệ thống dùng câu trả lời an toàn mặc định hay vẫn phát câu đã soạn lại, rồi ghi bổ sung vào lưu đồ nếu cần.
3. **Lệnh căn hướng cuối và quay mặt về người dùng có đi qua hệ số watchdog (4.15) hay không.** Theo review trước đây của tôi, chế độ căn hướng cuối không đi qua watchdog lệnh. Vì vậy, C6 hiện **không** vẽ nhánh này. Cần kiểm tra code hiện tại trước khi mô tả thêm.
4. **Có ngắt dừng khẩn tức thời từ ② và nhả dừng.** Firmware ngắt ngay khi nhận tín hiệu dừng khẩn từ ②. Sau khi ② nhả chốt dừng, cần xác nhận ④ có tự chạy lại khi nhận lệnh mới hay phải nhận lệnh xóa trạng thái trước.
