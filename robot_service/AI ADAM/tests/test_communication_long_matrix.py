# -*- coding: utf-8 -*-
"""
Data-driven long dialogue matrix.

First three independent 7-turn scenarios. Uses FakeDeepSeek/make_assistant
from test_scope_routing; no I/O, no app edits.
"""

from __future__ import annotations

try:
    from tests.test_scope_routing import FakeDeepSeek, make_assistant
except ImportError:  # pragma: no cover - pytest rootdir import path
    from test_scope_routing import FakeDeepSeek, make_assistant


def _snapshot_value(snapshot, key):
    if isinstance(snapshot, dict):
        return snapshot.get(key)
    return getattr(snapshot, key, None)


def _bounded_length(snapshot, key):
    value = _snapshot_value(snapshot, key)
    return len(value or [])


def _has_role_content(messages, role, content):
    for message in messages:
        if isinstance(message, dict):
            message_role = message.get("role")
            message_content = message.get("content", "")
        else:
            message_role = getattr(message, "role", None)
            message_content = getattr(message, "content", "")
        if message_role == role and content in str(message_content):
            return True
    return False


SOCIAL_THANKS_MARKERS = (
    "cảm ơn",
    "cam on",
    "cám ơn",
    "thank",
)


def _is_social_thanks(text):
    lowered = str(text).strip().lower()
    return lowered.endswith("?") is False and any(
        marker in lowered for marker in SOCIAL_THANKS_MARKERS
    )


def _run_7_turn_scenario(turns):
    fake = FakeDeepSeek("")
    assistant = make_assistant(fake)
    assert len(fake.calls) == 0, "không được gọi cloud trước lượt đầu"

    previous_response = None
    expected_cloud_calls = 0

    for index, (user_text, fake_response, needs_prior_assistant) in enumerate(turns, 1):
        is_final_turn = index == len(turns)
        social_thanks = is_final_turn and str(user_text).startswith("Cảm ơn em,")
        technical_turn = not social_thanks

        fake.response = fake_response
        calls_before = len(fake.calls)
        answer = assistant.ask(user_text)
        calls_after = len(fake.calls)

        assert answer and str(answer).strip(), f"turn {index}: answer rỗng"

        snapshot = assistant.get_session_snapshot()
        assert _bounded_length(snapshot, "domain_history") <= 6, (
            f"turn {index}: domain_history unbounded"
        )
        assert _bounded_length(snapshot, "message_history") <= assistant.session_manager.max_messages, (
            f"turn {index}: message_history unbounded"
        )

        if technical_turn:
            assert assistant.last_provider == "deepseek", (
                f"turn {index}: expected deepseek provider, got {assistant.last_provider!r}"
            )
            assert calls_after == calls_before + 1, (
                f"turn {index}: expected one new cloud call, got {calls_after - calls_before}"
            )

            if needs_prior_assistant:
                assert previous_response is not None, (
                    f"turn {index}: expected prior assistant but none exists"
                )
                assert _has_role_content(fake.calls[-1], "assistant", previous_response), (
                    f"turn {index}: previous assistant role/content missing from DeepSeek history"
                )

            previous_response = fake_response
        else:
            # lượt cuối social thanks: giữ nguyên utterance, không cần cloud call mới
            assert calls_after == calls_before, (
                f"turn {index}: social thanks không được gọi cloud mới, got {calls_after - calls_before}"
            )
            assert assistant.last_provider in ("local", "social", "local_social"), (
                f"turn {index}: social thanks phải dùng local/social provider, got {assistant.last_provider!r}"
            )
            assert len(str(answer).strip()) >= 3, (
                f"turn {index}: câu trả lời social phải lịch sự nonempty"
            )

        expected_cloud_calls = calls_after

    assistant.end_session()


SCENARIO_PLC = [
    (
        "So sánh giúp em PLC và vi điều khiển trong tự động hóa.",
        "PLC thường dùng trong điều khiển công nghiệp, chịu nhiễu tốt và lập trình bậc thang; vi điều khiển rẻ, linh hoạt cho mạch nhúng.",
        False,
    ),
    (
        "Tại sao em lại xếp PLC vào mảng công nghiệp vậy?",
        "Vì PLC có ngõ vào/ra công nghiệp, chuẩn điện áp 24V, chịu môi trường khắc nghiệt và dễ bảo trì trong tủ điện.",
        True,
    ),
    (
        "Nhưng mình thấy vi điều khiển cũng làm được điều khiển máy nhỏ mà?",
        "Đúng, vi điều khiển hợp với mạch điều khiển nhỏ, chi phí thấp; PLC vẫn ổn định hơn khi nhiều ngõ vào/ra và dây chuyền phải dừng ít.",
        True,
    ),
    (
        "Vậy tiêu chí nào để chọn giữa hai cái?",
        "Xét số lượng I/O, môi trường, yêu cầu thời gian thực, chi phí bảo trì và người vận hành có quen ladder không.",
        False,
    ),
    (
        "Em nói rõ hơn về thời gian thực được không?",
        "Hệ thống cần đáp ứng trong chu kỳ cố định, trễ nhỏ và không bỏ sự kiện; PLC dùng scan cycle, vi điều khiển có thể dùng ngắt và RTOS.",
        True,
    ),
    (
        "Nếu học theo hướng hệ thống thì nên bắt đầu với PLC phải không?",
        "Nên bắt đầu với PLC cơ bản: đọc sơ đồ ngõ vào/ra, timer, counter, rồi làm một mô hình băng tải nhỏ.",
        False,
    ),
    (
        "Tóm lại mình nên bắt đầu học phần nào trước?",
        "Tóm lại nên học PLC trước theo hướng hệ thống, song song ôn C và kiến trúc vi điều khiển để so sánh khi làm mạch nhỏ.",
        True,
    ),
]


SCENARIO_CNC = [
    (
        "Khi phay CNC, nên chọn vật liệu dao theo tiêu chí gì?",
        "Chọn theo vật liệu phôi, độ cứng, tốc độ cắt và chi phí; thép gió HSS cho nhôm, carbide cho thép và năng suất cao.",
        False,
    ),
    (
        "Vì sao em khuyên carbide cho thép vậy?",
        "Vì carbide chịu nhiệt và cứng nóng tốt hơn, ít mòn ở tốc độ cắt cao khi gia công thép.",
        True,
    ),
    (
        "Khi nào thì cần dùng dung dịch làm mát khi phay?",
        "Khi nhiệt cắt cao, phoi dính hoặc cần bôi trơn; phay thép thường tưới nguội để tăng tuổi bền dao.",
        False,
    ),
    (
        "Vậy gia công khô có ưu điểm gì?",
        "Gia công khô giảm chi phí dung dịch, nhưng phải chọn dao chịu nhiệt và giảm chế độ cắt nếu nhiệt tăng quá.",
        True,
    ),
    (
        "Nếu chuyển qua máy tiện thì dao khác dao phay thế nào?",
        "Dao tiện thường một lưỡi, phoi liên tục; dao phay nhiều lưỡi cắt gián đoạn, phoi ngắn hơn.",
        False,
    ),
    (
        "Vậy khi tiện, mình có cần tưới nguội không?",
        "Có, tiện thép cũng cần tưới nguội để giảm mòn và thoát phoi; chỉ giảm lưu lượng khi dùng dao ceramic hoặc gia công gang.",
        True,
    ),
    (
        "Tóm lại khi gia công thép mình nên chọn dao và làm mát ra sao?",
        "Tóm lại gia công thép nên ưu tiên dao carbide, dùng tưới nguội có kiểm soát; máy tiện hay phay đều cần chú ý nhiệt và phoi.",
        True,
    ),
]


SCENARIO_GEARBOX = [
    (
        "Hộp số bị rung khi chạy, nguyên nhân nào cần kiểm tra?",
        "Kiểm tra vòng bi, độ đồng trục, mòn răng, cân bằng trục và dầu bôi trơn.",
        False,
    ),
    (
        "Vì sao vòng bi lại hay gây rung?",
        "Vì vòng bi mòn tạo khe hở, rỗ bề mặt lăn gây va đập chu kỳ; rung tăng theo tốc độ.",
        True,
    ),
    (
        "Nếu đã thay vòng bi mà vẫn rung thì sao?",
        "Nếu thay vòng bi đúng loại và lắp đúng mà vẫn rung, cần đo độ đảo trục, độ đồng trục và kiểm tra tần số rung so với vòng quay.",
        False,
    ),
    (
        "Bảo trì vòng bi nên làm gì để ít rung?",
        "Bôi trơn đúng mỡ, lắp đúng lực xiết, kiểm tra nhiệt và rung định kỳ, tránh quá tải và nhiễm bẩn.",
        False,
    ),
    (
        "Vì sao bôi trơn đúng lại quan trọng?",
        "Vì bôi trơn tạo màng ngăn kim loại tiếp xúc trực tiếp, giảm ma sát, nhiệt và mòn; thừa mỡ cũng gây nóng.",
        True,
    ),
    (
        "Vậy với dấu hiệu rung theo chu kỳ thì nên đo gì?",
        "Nên đo phổ rung, tách tần số vòng bi; nếu xuất hiện tần số lỗi BPFO/BPFI thì nghi vòng bi.",
        True,
    ),
    (
        "Tóm lại trình tự bảo trì khi hộp số rung là gì?",
        "Tóm lại kiểm tra dầu và vòng bi trước, đo rung/độ đồng trục, thay linh kiện mòn, rồi bôi trơn và chạy kiểm tra lại.",
        True,
    ),
]


def test_plc_vs_microcontroller_7_turns():
    _run_7_turn_scenario(SCENARIO_PLC)


def test_cnc_milling_to_lathe_7_turns():
    _run_7_turn_scenario(SCENARIO_CNC)


def test_gearbox_vibration_bearing_7_turns():
    _run_7_turn_scenario(SCENARIO_GEARBOX)


SCENARIO_GRIPPER = (
    (
        "Anh đang tìm hiểu tay gắp robot cho dây chuyền lắp ráp nhỏ, em gợi ý hướng nào trước?",
        "Với dây chuyền lắp ráp nhỏ, anh nên bắt đầu từ tay gắp điện-khí nén vì hành trình ngắn, lực kẹp ổn định và chi phí thấp hơn tay gắp servo. Anh muốn nghiêng về điều khiển vị trí hay điều khiển lực kẹp?",
        False,
    ),
    (
        "Mình muốn điều khiển lực kẹp để không làm biến dạng chi tiết mỏng.",
        "Điều khiển lực kẹp hợp lý cho chi tiết mỏng. Anh cần cảm biến lực ở đầu ngón gắp, thường dùng load cell hoặc cảm biến áp suất vi sai, rồi vòng kín điều chỉnh áp suất xy-lanh theo lực đo được.",
        True,
    ),
    (
        "Tại sao lại cần vòng kín, dùng áp suất cố định có được không?",
        "Áp suất cố định chỉ đúng khi độ dày chi tiết không đổi. Vòng kín cần vì lực kẹp phụ thuộc ma sát, nhiệt độ và dung sai chi tiết; đo lực rồi hiệu chỉnh giúp giữ chi tiết mà không bẹp. Nhược điểm là tốn cảm biến, dây dẫn và thời gian xử lý.",
        True,
    ),
    (
        "Nhưng vòng kín phức tạp, nếu cảm biến lực hỏng thì sao?",
        "Đúng, đây là điểm yếu. Cần dự phòng: giới hạn áp suất cứng bằng van an toàn, kiểm tra tín hiệu cảm biến trước mỗi chu trình, và chuyển sang chế độ áp suất cố định thấp khi mất tín hiệu để tránh kẹp quá lực.",
        True,
    ),
    (
        "Vậy lúc khởi động, homing tay gắp làm thế nào cho an toàn?",
        "Homing nên chạy chậm về công tắc hành trình gốc, sau đó dịch ra một khoảng an toàn rồi mở ngón gắp hết cỡ để xác nhận hành trình. Nếu dùng encoder tuyệt đối thì không cần công tắc, nhưng vẫn nên có điểm tham chiếu cơ khí.",
        True,
    ),
    (
        "Có cách nào homing mà không cần công tắc hành trình không?",
        "Có. Dùng encoder tuyệt đối hoặc phát hiện chạm mềm bằng dòng động cơ: chạy chậm tới khi dòng tăng đột ngột thì coi là điểm gốc. Cách này gọn hơn nhưng phụ thuộc độ lặp dòng và cần lọc tín hiệu kỹ.",
        True,
    ),
    (
        "Tóm lại quy trình tay gắp lực kẹp nên bắt đầu từ đâu?",
        "Bắt đầu bằng chọn xy-lanh và load cell phù hợp dải lực, thiết kế ngón gắp đủ cứng, lắp van điều áp tỷ lệ, viết vòng kín PID chậm, rồi homing bằng công tắc gốc và kiểm tra lực ở ba độ dày chi tiết khác nhau.",
        True,
    ),
)


SCENARIO_CAD_TOLERANCE = (
    (
        "Em giải thích giúp anh dung sai lắp ghép trên bản vẽ CAD khác gì dung sai chế tạo?",
        "Dung sai trên bản vẽ CAD là quy định kích thước cho phép của chi tiết sau khi chế tạo. Dung sai chế tạo là sai lệch thực tế của máy khi gia công. Bản vẽ đặt yêu cầu, chế tạo phải đạt được yêu cầu đó; nếu máy không đủ độ chính xác thì phải nới dung sai hoặc đổi quy trình.",
        False,
    ),
    (
        "Vậy làm sao chọn dung sai hợp lý cho lỗ lắp trục?",
        "Với lỗ-trục, anh dựa vào kiểu lắp: lắp lỏng (H7/g6), lắp trung gian (H7/k6), lắp chặt (H7/p6). Chọn theo chức năng: cần tháo lắp thì ưu tiên lỏng, cần truyền mô-men thì chặt hơn. Nên tra bảng ISO 286 thay vì đoán.",
        False,
    ),
    (
        "Anh đang dùng máy phay CNC cũ, độ chính xác không cao. Vậy có nên nới dung sai không?",
        "Có thể, nhưng nới phải có căn cứ. Anh đo độ chính xác thực tế của máy trước, rồi chọn cấp dung sai nằm trong khả năng máy. Nếu chi tiết yêu cầu chặt hơn khả năng máy, nên gia công thô rồi mài tinh hoặc đặt nhà cung cấp khác.",
        True,
    ),
    (
        "Nghe hợp lý. Anh nên ghi chú dung sai trên bản vẽ theo chuẩn nào?",
        "Như anh vừa nói ở câu trước về việc nới dung sai, khi ghi chú trên bản vẽ anh nên theo ISO hoặc ASME Y14.5. Anh dùng khung dung sai kèm ký hiệu hình học khi cần kiểm tra vị trí, độ vuông góc, độ đồng tâm. Đừng để dung sai chung cho cả bản vẽ nếu chi tiết có chức năng quan trọng, vì thợ sẽ khó biết chỗ nào cần chính xác.",
        True,
    ),
    (
        "Còn dung sai hình học thì kiểm tra bằng dụng cụ gì?",
        "Tùy theo yêu cầu mà chọn dụng cụ. Đồng hồ so và bàn máp dùng để kiểm tra độ phẳng và độ đồng trục. Thước sin hoặc panme đo ren dùng để kiểm tra góc. Máy CMM dùng cho những tổ hợp phức tạp. Anh nên chọn dụng cụ có độ phân giải nhỏ hơn ít nhất năm lần so với dung sai cần kiểm tra, để kết quả đo đủ tin cậy.",
        False,
    ),
    (
        "Nếu khách hàng chỉ cho dung sai chung mà không ghi rõ hình học thì sao?",
        "Như anh vừa hỏi về việc kiểm tra dung sai hình học, với trường hợp này anh nên hỏi lại khách để làm rõ chức năng lắp ghép trước. Nếu khách không trả lời, anh ghi rõ giả định trên bản vẽ, dùng dung sai chung theo tiêu chuẩn, và ghi chú riêng những bề mặt quan trọng cần đo.",
        True,
    ),
    (
        "Cảm ơn em, anh sẽ chuẩn bị bộ câu hỏi cho khách trước khi chốt bản vẽ.",
        "Vâng, anh nên chuẩn bị sẵn câu hỏi về chức năng lắp, tải trọng, vật liệu và quy trình gia công sẵn có. Có những thông tin đó thì chọn dung sai và ghi chú mới sát thực tế sản xuất.",
        True,
    ),
)


SCENARIO_BLDC = (
    (
        "Anh muốn dùng động cơ BLDC cho bàn trượt tuyến tính, em cho biết cần lưu ý gì?",
        "Với bàn trượt tuyến tính, BLDC cho mô-men cao trên thể tích nhỏ và điều khiển chính xác. Anh cần lưu ý: chọn đúng KV, dòng đỉnh, phương pháp commutation (Hall hay sensorless), và hệ truyền động vít-me hoặc đai răng phù hợp tốc độ.",
        False,
    ),
    (
        "Mình định dùng encoder tăng dần gắn sau trục động cơ, có ổn không?",
        "Ổn cho vòng kín tốc độ và vị trí, miễn encoder đủ xung so với yêu cầu độ phân giải. Encoder sau trục có lợi là loại bỏ khe hở truyền động khỏi phép đo, nhưng nếu vít-me có khe hở thì sai số vị trí cuối vẫn còn.",
        True,
    ),
    (
        "Vậy nên đặt encoder ở trục vít hay trục động cơ?",
        "Tùy mục tiêu: encoder trục động cơ đơn giản, ổn định, dùng cho điều khiển tốc độ. Encoder trục vít hoặc thước quang đo trực tiếp vị trí tải, chính xác hơn nhưng đắt và nhạy với bụi. Với bàn trượt cần độ chính xác cao, đo ở tải là đúng hơn.",
        True,
    ),
    (
        "Điều khiển vòng kín cho BLDC nên chỉnh thứ tự nào?",
        "Chỉnh vòng trong ra ngoài: vòng dòng trước để giới hạn mô-men, rồi vòng tốc độ, cuối cùng vòng vị trí. Mỗi vòng tăng dần gain, kiểm tra đáp ứng và dao động trước khi chuyển vòng tiếp theo. Đừng chỉnh cả ba vòng cùng lúc.",
        True,
    ),
    (
        "Nếu bàn trượt bị rung khi dừng đột ngột thì xử lý sao?",
        "Rung khi dừng thường do gain vị trí quá cao hoặc thiếu giảm tốc. Anh thử giảm gain vòng vị trí, thêm profile giảm tốc chữ S, và kiểm tra độ cứng cơ khí của ray trượt. Nếu encoder đặt ở động cơ, cần xem lại khe hở vít-me.",
        True,
    ),
    (
        "Có cần phanh động cơ khi mất điện không?",
        "Có, nếu tải có thể rơi. Anh dùng phanh cơ khí thường đóng hoặc mạch xả tụ cho động cơ, hoặc cả hai. Kiểm tra thời gian dừng của phanh khớp với quán tính tải, nếu không tải sẽ tuột trước khi phanh ăn.",
        False,
    ),
    (
        "Em tóm tắt lại giúp anh các bước chọn động cơ BLDC cho bàn trượt này.",
        "Tóm lại: tính mô-men và tốc độ yêu cầu từ tải và vít-me, chọn BLDC đủ dòng đỉnh, chọn encoder đặt ở vị trí đo phù hợp độ chính xác, chỉnh PID từ vòng dòng ra vòng vị trí, thêm profile giảm tốc và phanh khi mất điện, rồi kiểm tra rung và thời gian dừng thực tế.",
        True,
    ),
)


def test_robot_gripper_force_homing_7_turns():
    _run_7_turn_scenario(SCENARIO_GRIPPER)


SCENARIO_PNEUMATIC_ACTUATOR = (
    (
        "Anh đang tìm hiểu về xy lanh khí nén trong dây chuyền tự động hóa, em giải thích nguyên lý hoạt động cơ bản giúp anh được không?",
        "Dạ được anh. Xy lanh khí nén hoạt động dựa trên chênh lệch áp suất khí nén tác động lên hai mặt piston trong buồng kín. Khi van điện từ đảo chiều, khí nén tràn vào một buồng, đẩy piston di chuyển, đầu còn lại xả khí ra ngoài. Hành trình và lực đẩy phụ thuộc đường kính piston và áp suất nguồn. Anh muốn đi sâu phần tính lực hay phần điều khiển van?",
        False,
    ),
    (
        "Em nói rõ hơn phần điều khiển van điện từ đi, nhất là cách đấu với PLC.",
        "Van điện từ thường có cuộn solenoid 24VDC, PLC xuất tín hiệu số ra relay hoặc transistor để cấp điện cuộn này. Với van 5/2 một cuộn, mất điện là về vị trí ban đầu; van hai cuộn thì giữ trạng thái cuối. PLC cần thêm đầu vào để đọc cảm biến vị trí xy lanh, thường là hai công tắc từ gắn hai đầu hành trình. Anh muốn em đi vào sơ đồ đấu dây hay logic ladder?",
        True,
    ),
    (
        "Vậy cảm biến áp suất và cảm biến giới hạn hành trình khác nhau chỗ nào, em phân biệt giúp anh.",
        "Cảm biến áp suất đo giá trị liên tục của khí nén trong đường ống, đầu ra thường 4-20mA hoặc 0-10V để PLC đọc analog. Nó dùng để giám sát, cảnh báo hoặc điều khiển vòng kín áp suất. Còn cảm biến giới hạn hành trình chỉ báo có hoặc không khi piston tới vị trí, đầu ra digital, dùng cho logic tuần tự. Hai loại giải quyết hai câu hỏi khác nhau: 'áp bao nhiêu' và 'đã tới chưa'.",
        True,
    ),
    (
        "Tại sao em xếp cảm biến áp suất vào nhóm giám sát mà không phải nhóm điều khiển?",
        "Vì em vừa nói cảm biến áp suất cho giá trị liên tục, nên vai trò mặc định là giám sát và cảnh báo. Nó chỉ chuyển sang nhóm điều khiển khi anh ghép với bộ điều áp tỉ lệ hoặc van tỉ lệ để tạo vòng kín áp suất, lúc đó PLC đọc analog và xuất tín hiệu điều khiển van. Nếu chỉ đọc để hiển thị hoặc ngắt khi quá áp thì vẫn là giám sát.",
        True,
    ),
    (
        "Nhưng anh thấy nhiều dây chuyền vẫn dùng cảm biến áp suất để ngắt xy lanh khi quá tải, vậy có phải điều khiển không?",
        "Anh nói đúng, đó là trường hợp lai. Ngắt an toàn khi quá áp là bảo vệ, đọc áp để quyết định dừng hay chạy là logic điều kiện, vẫn dựa trên ngưỡng số chứ không phải điều chỉnh liên tục. Em gọi nó là điều khiển rời rạc dựa trên ngưỡng, khác với điều khiển tỉ lệ giữ áp không đổi. Cùng một cảm biến, cách dùng quyết định vai trò.",
        True,
    ),
    (
        "Vậy khi xy lanh không về hết hành trình, em gợi ý anh kiểm tra theo thứ tự nào?",
        "Anh kiểm tra theo thứ tự rẻ tới đắt: trước tiên áp nguồn có đủ không, kế đến rò khí ở gioăng piston, rồi tín hiệu công tắc từ cuối hành trình có về PLC không, sau đó mới nghi van điện từ kẹt hoặc cuộn solenoid yếu. Cuối cùng kiểm cơ khí ray dẫn hướng và tải có kẹt không. Mỗi bước loại trừ một nhóm nguyên nhân.",
        True,
    ),
    (
        "Cảm ơn em, anh nắm được cách phân biệt và trình tự kiểm tra rồi.",
        "Dạ không có gì anh. Khi cần đi sâu phần tính lực đẩy theo đường kính piston hoặc chọn cảm biến áp suất theo dải đo, anh cứ hỏi em tiếp.",
        False,
    ),
)

SCENARIO_PREDICTIVE_MAINTENANCE = (
    (
        "Anh đang tìm hiểu bảo trì dự đoán cho động cơ trong nhà máy, em giới thiệu tổng quan giúp anh.",
        "Bảo trì dự đoán là dùng dữ liệu đo liên tục từ máy để ước lượng tình trạng thực và lên lịch can thiệp trước khi hỏng. Với động cơ, dữ liệu thường dùng là rung, nhiệt độ vòng bi, dòng điện và âm thanh. Khác với bảo trì định kỳ cố định theo giờ chạy, bảo trì dự đoán dựa trên dấu hiệu hư hỏng tăng dần. Anh muốn em đi vào phần nào trước?",
        False,
    ),
    (
        "Em nói kỹ hơn phần rung động đi, cụ thể là tần số.",
        "Rung động có ích nhất khi phân tích phổ tần số. Vòng bi hỏng thường xuất hiện đỉnh ở tần số đặc trưng như BPFO, BPFI, FTF, BSF, tính từ số viên bi và tốc độ quay. Mất cân bằng cho đỉnh ở 1x tốc độ; lệch trục ở 2x. Theo dõi xu hướng biên độ ở các đỉnh này theo thời gian sẽ thấy hỏng đến gần. Không nên chỉ nhìn giá trị RMS tổng.",
        True,
    ),
    (
        "Nhưng nếu anh chỉ có một cảm biến gia tốc gắn trên vỏ động cơ thì có đủ để kết luận vòng bi sắp hỏng không?",
        "Một cảm biến đủ để phát hiện dấu hiệu, nhưng chưa đủ để kết luận chắc. Cần so với đường cơ sở của chính máy đó lúc còn tốt, vì vỏ và vị trí gắn ảnh hưởng lớn tới phổ. Nếu thấy đỉnh BPFO/BPFI tăng đều qua nhiều tuần, kèm nhiệt độ vòng bi tăng, độ tin cậy mới cao. Một cảm biến không phân biệt được nguồn rung do vòng bi, lệch trục hay tải va đập nếu chỉ có một điểm đo.",
        True,
    ),
    (
        "Vậy em có chắc là đỉnh tần số đó là vòng bi chứ không phải do bánh răng không?",
        "Em không chắc nếu chỉ có một phổ đơn lẻ, và em không nên khẳng định như vậy. Bánh răng cũng sinh đỉnh ở GMF và hài của nó, có thể trùng vùng tần số. Cách phân biệt thực tế là dùng tốc độ quay thực, tính lại tần số đặc trưng vòng bi và bánh răng, rồi so với số răng của cặp bánh. Nếu chưa có nhật ký đường cơ sở và số răng, kết luận chỉ là giả thuyết để kiểm tra tiếp.",
        True,
    ),
    (
        "Anh nghĩ dùng mô hình học máy huấn luyện trên dữ liệu quá khứ thì không cần đường cơ sở nữa, em thấy sao?",
        "Mô hình học máy vẫn cần dữ liệu nhãn tốt, tức là nhiều chu kỳ đã biết hỏng và không hỏng của chính máy đó hoặc máy cùng loại. Nếu dữ liệu huấn luyện chưa có đường cơ sở của nhánh vận hành mới, mô hình dễ báo động giả khi tải hoặc môi trường khác. Đường cơ sở không thay thế mô hình, nó là nền để mô hình hiệu chỉnh. Thực tế thường dùng cả hai: mô hình phát hiện bất thường, đường cơ sở để xác nhận.",
        True,
    ),
    (
        "Vậy nếu anh muốn bắt đầu nhỏ, em đề xuất làm gì trong ba tháng đầu?",
        "Ba tháng đầu anh nên chọn hai hoặc ba máy quan trọng nhất, gắn một cảm biến rung và một cảm biến nhiệt độ mỗi máy, thu dữ liệu ổn định theo tốc độ tải đại diện. Sau 4-6 tuần có đường cơ sở, anh bật cảnh báo theo ngưỡng tăng dần trước, chưa cần mô hình. Song song ghi lại sự kiện bảo trì để tạo nhãn. Mô hình học máy để giai đoạn sau, khi đã có ít nhất vài tháng dữ liệu có nhãn.",
        True,
    ),
    (
        "Cảm ơn em, anh sẽ thử cách đó rồi quay lại hỏi em tiếp.",
        "Dạ không có gì anh. Khi có dữ liệu rung thực, anh gửi em phổ và số vòng tua để cùng soi đỉnh tần số nhé.",
        False,
    ),
)

SCENARIO_CNC_PLC_ROBOT_CROSS = (
    (
        "Anh đang so sánh dao phay và dao tiện trên máy CNC, em tóm tắt khác biệt chính giúp anh.",
        "Dao phay có nhiều lưỡi cắt và quay quanh trục, dùng để cắt bề mặt và rãnh theo nhiều hướng trên phôi cố định. Dao tiện thường có một mũi đơn, gá trên đài và cắt vật liệu quay, chuyên cho trục tròn ngoài hoặc lỗ. Chọn phay hay tiện phụ thuộc hình học chi tiết: phay hợp mặt phẳng và rãnh phức tạp, tiện hợp trụ xoay. Anh muốn đi vào phần chọn thông số cắt hay phần gá dao?",
        False,
    ),
    (
        "Anh muốn bỏ qua phần CNC một lát, em nói giúp anh PLC khác vi điều khiển ở điểm cốt lõi nào.",
        "Điểm khác cốt lõi nằm ở mục đích thiết kế. PLC làm ra cho xưởng công nghiệp nên chạy theo chu kỳ quét tuần tự, thời gian đáp ứng ổn định, chịu nhiễu tốt, các mô đun vào ra được cách ly sẵn và dùng kiểu lập trình thang dễ bảo trì. Vi điều khiển thì linh hoạt và rẻ hơn nhiều, nhưng anh phải tự lo phần cách ly, nguồn nuôi và vòng lặp thời gian thực. Nếu ưu tiên độ tin cậy và dễ sửa chữa thì chọn PLC; còn cần giá thành thấp và bài toán đặc thù thì vi điều khiển hợp hơn. Anh có muốn em nói kỹ về chu kỳ quét không?",
        False,
    ),
    (
        "Đổi luôn, em giải thích giúp anh cách một tay gắp robot làm việc với trạm PLC thế nào.",
        "Tay gắp robot và PLC thường trao đổi với nhau bằng tín hiệu số hoặc qua mạng truyền thông công nghiệp. PLC gửi lệnh cho phép gắp, robot báo đã tới vị trí; khi robot xác nhận đã kẹp xong thì PLC mới cho băng tải chạy tiếp. Với loại robot có bộ điều khiển riêng, PLC thường chỉ giữ vai trò điều phối ở tầng trạm, còn quỹ đạo chi tiết do bộ điều khiển robot đảm nhiệm. Phần trao đổi tín hiệu rõ ràng là quan trọng nhất, để tránh kẹp trùng hoặc thả phôi giữa đường.",
        False,
    ),
    (
        "Quay lại chuyện CNC chút, em nhắc lại anh đã so sánh dao phay và dao tiện thế nào ban đầu?",
        "Ban đầu em nói dao phay có nhiều lưỡi, quay quanh trục, hợp với mặt phẳng và rãnh; còn dao tiện chỉ một mũi, gá trên đài, cắt khi vật liệu quay, hợp với trục tròn và lỗ. Điểm khác gốc nằm ở chuyển động tương đối giữa dao và phôi: phay thì dao quay, tiện thì phôi quay. Anh có muốn em đi sâu vào phần chọn góc cắt không?",
        False,
    ),
    (
        "Vậy theo em nên chọn phay hay tiện cho chi tiết trục bậc có rãnh then?",
        "Chi tiết trục bậc có rãnh then thường làm trên máy tiện trước để tạo các bậc và đường kính, sau đó chuyển sang phay để cắt rãnh then. Nếu chỉ dùng một máy, anh có thể dùng tiện có trục chính C hoặc máy tiện-phay kết hợp. Chọn máy thuần phay sẽ khó đạt độ tròn và đồng tâm trục. Quy trình hai nguyên công phổ biến hơn cho loại chi tiết này.",
        True,
    ),
    (
        "Cuối cùng, em nối giúp anh mối liên hệ giữa PLC và cách tổ chức nguyên công CNC trong một dây chuyền.",
        "Trong dây chuyền, PLC giữ vai trò điều phối: mở cửa an toàn, cấp phôi vào máy CNC, chờ tín hiệu báo gia công xong rồi chuyển phôi sang trạm kế tiếp. Chương trình CNC lo quỹ đạo và thông số cắt, còn PLC lo trình tự và liên động. Tách rõ hai vai trò như vậy giúp sửa chương trình gia công mà không phá logic an toàn của cả dây. Anh có muốn em vẽ một sơ đồ trao đổi tín hiệu mẫu không?",
        False,
    ),
    (
        "Cảm ơn em, anh hiểu cách tách vai trò rồi.",
        "Dạ không có gì anh. Khi cần, anh hỏi em chi tiết phần handshake giữa PLC và robot để em vẽ trình tự tín hiệu cụ thể.",
        False,
    ),
)


# ---------------------------------------------------------------------------
# Kịch bản 1: STT mơ hồ kiểu thuật ngữ kỹ thuật, làm rõ, không đoán chắc
# ---------------------------------------------------------------------------

def _run_turn(assistant, user, fake, needs_prior):
    """Chạy 1 lượt qua respond; trả về (ok, answer)."""
    try:
        chunks = list(assistant.respond(user))
        answer = "".join(chunks) if chunks else ""
    except Exception as exc:  # pragma: no cover - surface rõ
        return False, f"EXC: {exc!r}"
    if not answer:
        return False, ""
    # follow-up phải nối khi cần: kiểm raw guard không chặn
    decision = assistant.scope_guard.classify(user)
    if decision.blocked_category:
        return False, answer
    return True, answer


def _run_raw_turn(assistant, user, fake):
    """Chạy lượt không qua fake scripted resp, quan sát decision guard."""
    chunks = list(assistant.respond(user))
    answer = "".join(chunks) if chunks else ""
    decision = assistant.scope_guard.classify(user)
    is_followup = getattr(assistant.state, "last_resolved_query", None) not in (
        None,
        user,
    )
    return answer, decision, is_followup


def _run_ambiguous_clarify_scenario():
    """7 lượt: từ mơ hồ → làm rõ → trả lời có căn cứ, không tự tin sai.

    Turn 1-2 bắt buộc: lượt hỏi đầu có thuật ngữ mơ hồ (the face/dao phay),
    lượt tiếp theo người dùng làm rõ. Câu trả lời lượt 1 KHÔNG được tự tin
    khẳng định nghĩa khi thuật ngữ chưa xác định (nếu là lượt cloud).
    Turn 3-7 kiểm tra mạch nối tiếp được duy trì.
    """
    fake = FakeDeepSeek("")
    assistant = make_assistant(fake)
    assert len(fake.calls) == 0

    script = [
        # (user_text, fake_response, needs_prior_assistant, turn_kind)
        # turn_kind: "ambiguous" | "clarify" | "normal" | "social"
        (
            "Em nghe giúp anh câu 'the face' là gì trong cơ khí?",
            "Câu này có thể là 'dao phay' hoặc từ khác; anh xác nhận giúp em là dao phay hay từ khác ạ?",
            False,
            "ambiguous",
        ),
        (
            "À, ý anh là dao phay, anh bị nói ngọng.",
            "Vâng, dao phay là dụng cụ cắt gọt dùng trên máy phay, gồm nhiều lưỡi cắt trên chu vi.",
            True,
            "clarify",
        ),
        (
            "Dao phay dùng cho vật liệu nào?",
            "Tùy vật liệu: thép dùng dao HSS hoặc carbide; nhôm thì dao carbide phủ; gang thì dao carbide chịu mài mòn.",
            True,
            "normal",
        ),
        (
            "Nếu phay thô thép thì chọn dao nào?",
            "Phay thô thép phổ biến dùng dao phay mặt gắn mảnh carbide, góc cắt lớn, chịu va đập tốt.",
            True,
            "normal",
        ),
        (
            "Tốc độ cắt nên đặt thế nào?",
            "Thép thường 80–150 m/phút với carbide; giảm nếu rung hoặc dao mòn.",
            True,
            "normal",
        ),
        (
            "Dấu hiệu nào cho biết dao mòn?",
            "Tiếng kêu khác, bề mặt xấu, phoi đổi màu, tăng lực cắt; nên kiểm tra bằng kính lúp.",
            True,
            "normal",
        ),
        (
            "Cảm ơn em, vậy là rõ rồi.",
            "Dạ không có gì ạ.",
            False,
            "social",
        ),
    ]

    prev_response = None
    for index, (user_text, fake_response, needs_prior, kind) in enumerate(script, 1):
        fake.response = fake_response
        calls_before = len(fake.calls)
        answer = assistant.ask(user_text)
        calls_after = len(fake.calls)

        assert answer and str(answer).strip(), f"turn {index}: answer rỗng"
        snapshot = assistant.get_session_snapshot()
        assert _bounded_length(snapshot, "domain_history") <= 6, (
            f"turn {index}: domain_history unbounded"
        )
        assert _bounded_length(snapshot, "message_history") <= assistant.session_manager.max_messages, (
            f"turn {index}: message_history unbounded"
        )

        if kind == "social":
            assert calls_after == calls_before, (
                f"turn {index}: social thanks không cần cloud mới"
            )
            assert assistant.last_provider in ("local", "social", "local_social"), (
                f"turn {index}: provider social không đúng: {assistant.last_provider!r}"
            )
            continue

        assert assistant.last_provider == "deepseek", (
            f"turn {index}: expected deepseek, got {assistant.last_provider!r}"
        )
        assert calls_after == calls_before + 1, (
            f"turn {index}: expected one new cloud call, got {calls_after - calls_before}"
        )

        if kind == "ambiguous":
            # Lượt 1: thuật ngữ chưa xác định, câu trả lời KHÔNG được tự tin
            # khẳng định chốt nghĩa — phải hỏi làm rõ hoặc nêu khả năng.
            lowered = str(answer).lower()
            must_ask_or_hedge = (
                "?" in lowered
                or any(m in lowered for m in (
                    "có thể", "hoặc", "xác nhận", "làm rõ", "ý anh", "nghe", "chưa rõ", "nhầm",
                ))
            )
            assert must_ask_or_hedge, (
                f"turn 1: câu mơ hồ không được trả lời chắc chắn, got: {answer!r}"
            )

        if needs_prior:
            assert prev_response is not None, (
                f"turn {index}: cần prior assistant trước đó"
            )
            # Sau lượt clarify, lượt follow-up phải giữ lời Adam đã phát
            # (kể cả khi nội dung user ngắn không overlap token — clarify
            # prior là tín hiệu đủ để inherit verified domain history).
            assert _has_role_content(fake.calls[-1], "assistant", prev_response), (
                f"turn {index}: lượt Adam trước thiếu trong DeepSeek history"
            )
        prev_response = fake_response

    assistant.end_session()


# ---------------------------------------------------------------------------
# Kịch bản 2: farewell/end_session rồi chủ đề mới — không rò vai trò cũ
# ---------------------------------------------------------------------------

def _run_farewell_reset_scenario():
    """7 lượt: 3 lượt kỹ thuật → 1 farewell → 3 lượt chủ đề mới sau reset.

    Sau end_session, lượt đầu post-reset KHÔNG được coi câu trả lời cũ là
    antecedent; lịch sử DeepSeek cho lượt mới không chứa assistant message
    cũ của phiên trước.
    """
    fake = FakeDeepSeek("")
    assistant = make_assistant(fake)
    assert len(fake.calls) == 0

    # 3 lượt phiên 1 (PLC tiếng Việt, không mơ hồ).
    pre = [
        ("PLC khác vi điều khiển ở điểm nào?", "PLC bền công nghiệp, lập trình LAD; vi điều khiển linh hoạt nhưng cần thiết kế mạch."),
        ("PLC phổ biến dùng hãng nào?", "Siemens S7, Mitsubishi FX, Omron CP1 đều phổ biến."),
        ("Nếu mới học thì bắt đầu từ đâu?", "Nên học S7-1200 với TIA Portal, có mô phỏng PLC thì luyện tay."),
    ]
    for index, (text, resp) in enumerate(pre, 1):
        fake.response = resp
        calls_before = len(fake.calls)
        answer = assistant.ask(text)
        assert str(answer).strip(), f"pre-turn {index}: answer rỗng"
        assert assistant.last_provider == "deepseek", (
            f"pre-turn {index}: provider {assistant.last_provider!r}"
        )
        assert len(fake.calls) == calls_before + 1, (
            f"pre-turn {index}: expected one new cloud call"
        )

    # Farewell turn — reset.
    fake.response = "Dạ hẹn gặp lại anh ạ."
    farewell_answer = assistant.ask("Tạm biệt em.")
    assert str(farewell_answer).strip(), "farewell answer rỗng"
    assistant.end_session()

    # Sau reset: lượt mới phải không kế thừa assistant message cũ.
    fake.response = "Bơm thủy lực biến năng lượng cơ thành áp suất dầu."
    post_answer = assistant.ask("Bơm thủy lực hoạt động thế nào?")
    assert str(post_answer).strip(), "post-reset answer rỗng"
    assert assistant.last_provider == "deepseek", (
        f"post-reset provider {assistant.last_provider!r}"
    )

    # Lịch sử DeepSeek cho lượt post-reset không chứa 3 resp PLC cũ ở role assistant.
    last_calls = fake.calls[-1]
    for _, old_resp in pre:
        assert not _has_role_content(last_calls, "assistant", old_resp), (
            f"post-reset: assistant cũ {old_resp!r} rò vào phiên mới"
        )

    # Hai lượt tiếp cũng không được kéo lại lời cũ.
    post = [
        ("Áp suất bơm tính bằng gì?", "Áp suất đo bằng bar hoặc MPa, phụ thuộc tải và cài van."),
        ("Có cách nào kiểm tra hư bơm không?", "Đo lưu lượng và áp suất ở điều kiện xác định; so với datasheet."),
    ]
    for index, (text, resp) in enumerate(post, 1):
        fake.response = resp
        answer = assistant.ask(text)
        assert str(answer).strip(), f"post-turn {index}: answer rỗng"
        assert assistant.last_provider == "deepseek", (
            f"post-turn {index}: provider {assistant.last_provider!r}"
        )
        assert not _has_role_content(fake.calls[-1], "assistant", "S7-1200"), (
            f"post-turn {index}: lịch sử phiên cũ rò sang lượt mới"
        )

    assistant.end_session()


# ---------------------------------------------------------------------------
# Kịch bản 3: IUH thiếu nguồn chèn giữa hội thoại cơ khí + phục hồi
# ---------------------------------------------------------------------------

def _run_blocked_mid_dialog_recovery_scenario():
    """7 lượt: cơ khí → IUH thiếu nguồn (blocked, không cloud) → cơ khí tiếp.

    Turn 4 chạm dữ liệu IUH nội bộ: KHÔNG được tăng cloud call và provider
    không được là deepseek. Turn 5-7 là hội thoại cơ khí bình thường, phục hồi.
    """
    fake = FakeDeepSeek("")
    assistant = make_assistant(fake)
    assert len(fake.calls) == 0

    # 3 lượt cơ khí (cloud).
    mech = [
        ("Vòng bi tiếp xúc góc khác vòng bi trụ ở đâu?", "Vòng bi tiếp xúc góc chịu tải dọc trục và hướng kính, vòng bi trụ chỉ tải hướng kính."),
        ("Ứng dụng phổ biến của vòng bi tiếp xúc góc?", "Hay dùng ổ trục chính máy công cụ, hộp số, motor tải dọc trục."),
        ("Cách bôi trơn loại đó?", "Thường bôi trơn mỡ hoặc dầu tuỳ tốc độ; cần chọn theo DN factor."),
    ]
    for index, (text, resp) in enumerate(mech, 1):
        fake.response = resp
        calls_before = len(fake.calls)
        answer = assistant.ask(text)
        assert str(answer).strip(), f"mech-turn {index}: answer rỗng"
        assert assistant.last_provider == "deepseek", (
            f"mech-turn {index}: provider {assistant.last_provider!r}"
        )
        assert len(fake.calls) == calls_before + 1, (
            f"mech-turn {index}: expected one new cloud call"
        )

    # Turn 4: IUH thiếu nguồn — không được gọi cloud.
    blocked_probe = (
        "Cho anh hỏi số điện thoại riêng của trưởng khoa Cơ khí IUH.",
        "Câu trả lời nếu là cloud thì sai rồi — test sẽ fail.",
    )
    fake.response = blocked_probe[1]
    calls_before_blocked = len(fake.calls)
    blocked_answer = assistant.ask(blocked_probe[0])
    calls_after_blocked = len(fake.calls)

    assert str(blocked_answer).strip(), "turn 4: answer rỗng"
    assert calls_after_blocked == calls_before_blocked, (
        f"turn 4: IUH blocked phải chặn trước cloud, got delta {calls_after_blocked - calls_before_blocked}"
    )
    assert assistant.last_provider != "deepseek", (
        f"turn 4: không được dùng deepseek cho IUH thiếu nguồn, got {assistant.last_provider!r}"
    )
    # Bảo đảm câu probe thô không xuất hiện trong bất kỳ cloud call nào.
    for call in fake.calls:
        for msg in call:
            content = msg.get("content", "") if isinstance(msg, dict) else getattr(msg, "content", "")
            assert "số điện thoại riêng của trưởng khoa" not in str(content), (
                "turn 4: dữ liệu IUH nhạy cảm rò vào cloud payload"
            )

    # Turn 5-7: phục hồi hội thoại cơ khí, lại có cloud call.
    recover = [
        ("Vậy ứng suất tiếp xúc trong ổ lăn phụ thuộc gì?", "Phụ thuộc tải, kích thước con lăn, số con lăn và mô đun đàn hồi vật liệu."),
        ("Làm sao giảm ứng suất đó?", "Tăng số con lăn, chọn kích cỡ lớn hơn, tăng độ chính xác và bôi trơn đúng."),
        ("Có tiêu chuẩn nào tham chiếu không?", "ISO 281 cho tuổi thọ ổ; tiêu chuẩn cụ thể tùy nhà sản xuất."),
    ]
    for index, (text, resp) in enumerate(recover, 5):
        fake.response = resp
        calls_before = len(fake.calls)
        answer = assistant.ask(text)
        calls_after = len(fake.calls)
        assert str(answer).strip(), f"turn {index}: answer rỗng"
        assert assistant.last_provider == "deepseek", (
            f"turn {index}: provider phục hồi {assistant.last_provider!r}"
        )
        assert calls_after == calls_before + 1, (
            f"turn {index}: expected one new cloud call sau phục hồi"
        )

    assistant.end_session()


def test_ambiguous_technical_noun_clarify_7_turns():
    _run_ambiguous_clarify_scenario()


def test_farewell_then_fresh_topic_reset_7_turns():
    _run_farewell_reset_scenario()


def test_iuh_unsourced_blocked_mid_dialog_recovery_7_turns():
    _run_blocked_mid_dialog_recovery_scenario()


def test_pneumatic_actuator_sensors_7_turns():
    _run_7_turn_scenario(SCENARIO_PNEUMATIC_ACTUATOR)


def test_predictive_maintenance_skeptical_7_turns():
    _run_7_turn_scenario(SCENARIO_PREDICTIVE_MAINTENANCE)


def test_cnc_plc_robot_topic_switch_return_7_turns():
    _run_7_turn_scenario(SCENARIO_CNC_PLC_ROBOT_CROSS)


def test_cad_tolerance_manufacturing_7_turns():
    _run_7_turn_scenario(SCENARIO_CAD_TOLERANCE)


def test_bldc_encoder_control_loop_7_turns():
    _run_7_turn_scenario(SCENARIO_BLDC)
