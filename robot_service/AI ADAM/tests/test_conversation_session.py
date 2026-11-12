import os
import sqlite3
import tempfile
import unittest

from src.conversation import ContextResolver, EntityMemory, SessionManager


class ConversationSessionTests(unittest.TestCase):
    def test_reference_to_adam_answer_does_not_resolve_old_room(self):
        state = SessionManager().start_session()
        state.active_room = {"name": "Phòng thực hành PLC", "code": "X01"}
        resolver = ContextResolver()
        for query in (
            "Em vừa nói kiểm chu kỳ cập nhật. Nếu đồng hồ màn hình sai giờ thì sao?",
            "Tóm lại lời em, cần ghi những mốc thời gian nào?",
        ):
            result = resolver.resolve(query, state)
            self.assertFalse(result.needs_clarification)
            self.assertEqual(result.resolved_query, query)
        self.assertTrue(resolver.resolve("Phòng đó ở đâu?", state).is_follow_up)

    def test_technical_topic_does_not_resolve_person_or_department(self):
        """Follow-up dao phay và đổi ý gia công mẫu thật không được kéo sang
        active_person/department. Guard lookup nhân sự/phòng vẫn giữ."""
        resolver = ContextResolver()

        # Positive: mạch dao phay, câu hỏi tiếng ồn tăng.
        state = SessionManager().start_session()
        state.active_person = {"name": "Nguyễn Văn A", "code": "A01"}
        state.active_department = {"name": "Bộ môn Chế tạo máy"}
        state.domain_history = [
            {"role": "user", "content": "Dao phay mòn thì biểu hiện thế nào?"},
            {"role": "assistant", "content": "Tiếng ồn tăng, bề mặt xấu, lực cắt tăng."},
        ]
        result = resolver.resolve(
            "Nếu tiếng ồn tăng, có chắc chỉ do dao mòn không?", state
        )
        self.assertFalse(result.needs_clarification)
        self.assertEqual(result.resolved_query, result.original_query)

        # Positive: sau tư vấn ngành, hỏi Chế tạo máy có gì tìm hiểu.
        state2 = SessionManager().start_session()
        state2.active_person = {"name": "Trần Thị B", "code": "B02"}
        state2.active_department = {"name": "Phòng Đào tạo"}
        state2.active_major = {"name": "Cơ điện tử"}
        state2.domain_history = [
            {"role": "user", "content": "Em đang phân vân Cơ điện tử và Cơ khí."},
            {"role": "assistant", "content": "Cơ điện tử thiên về điều khiển, tự động hóa."},
        ]
        result2 = resolver.resolve(
            "Nếu bạn ấy đổi ý và muốn thử gia công mẫu thật, Chế tạo máy có gì để tìm hiểu?",
            state2,
        )
        self.assertFalse(result2.needs_clarification)
        self.assertEqual(result2.resolved_query, result2.original_query)

        # Negative: câu lookup nhân sự/phòng vẫn phải kéo active_person.
        state3 = SessionManager().start_session()
        state3.active_person = {"name": "Nguyễn Văn A", "code": "A01"}
        lookup = resolver.resolve("Người đó dạy môn gì?", state3)
        self.assertTrue(lookup.is_follow_up)

        # Negative: hỏi số phòng với active_room vẫn resolve.
        state4 = SessionManager().start_session()
        state4.active_room = {"name": "Phòng thực hành CNC", "code": "X02"}
        room_lookup = resolver.resolve("Phòng đó ở đâu?", state4)
        self.assertTrue(room_lookup.is_follow_up)

    def test_verified_domain_challenge_does_not_request_staff(self):
        state = SessionManager().start_session()
        state.active_major = {"name": "Chế tạo máy"}
        state.domain_history = [
            {"role": "user", "content": "Robot hàn laser trên thép hoạt động thế nào?"},
            {"role": "assistant", "content": "Công suất và tốc độ quyết định năng lượng đường hàn."},
        ]
        result = ContextResolver().resolve(
            "Nếu đường hàn nhìn đẹp nhưng bên trong có rỗ khí, em còn tin ảnh bề mặt không?", state
        )
        self.assertFalse(result.needs_clarification)
        self.assertEqual(result.resolved_query, result.original_query)
        noisy = ContextResolver().resolve(
            "Nếu đường hàn nhìn đẹp nhưng bên trong có dầu khí em còn dựa vào ảnh bề mặt không?", state
        )
        self.assertFalse(noisy.needs_clarification)
        self.assertEqual(noisy.resolved_query, noisy.original_query)
        self.assertTrue(ContextResolver().resolve("Ngành này học mấy năm?", state).is_follow_up)

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.temp_dir.name, "test_knowledge.db")
        connection = sqlite3.connect(self.db_path)
        connection.executescript(
            """
            CREATE TABLE nhan_su (
                id INTEGER PRIMARY KEY,
                ho_ten TEXT,
                hoc_ham_hoc_vi TEXT,
                chuc_vu TEXT,
                bo_mon TEXT,
                phong_lam_viec TEXT
            );
            CREATE TABLE phong_ban (
                id INTEGER PRIMARY KEY,
                ma_phong TEXT,
                ten_tieng_viet TEXT,
                aliases TEXT
            );
            CREATE TABLE nganh_dao_tao (
                id INTEGER PRIMARY KEY,
                ma_nganh TEXT,
                ten_tieng_viet TEXT,
                ten_tieng_anh TEXT
            );
            INSERT INTO nhan_su VALUES (
                37, 'Lê Ngọc Trân', 'TS', 'Trưởng Bộ môn',
                'Bộ môn Cơ điện tử', 'Phòng X03.06 (Nhà X, Lầu 3)'
            );
            INSERT INTO phong_ban VALUES (
                8, 'X03.06', 'Phòng Trưởng bộ môn Cơ điện tử',
                'x3.6, phong truong bo mon co dien tu'
            );
            INSERT INTO nganh_dao_tao VALUES (
                3, '7510203', 'Công nghệ Kỹ thuật Cơ điện tử',
                'Mechatronics Engineering Technology'
            );
            """
        )
        connection.commit()
        connection.close()

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_follow_up_room_resolves_to_active_person(self):
        manager = SessionManager()
        state = manager.start_session()
        memory = EntityMemory(self.db_path)
        memory.update_state(
            state,
            "Trưởng bộ môn Cơ điện tử là ai?",
            "Họ tên: Tiến sĩ Lê Ngọc Trân - Chức vụ: Trưởng Bộ môn",
        )

        result = ContextResolver().resolve("Phòng đó ở đâu?", state)

        self.assertTrue(result.is_follow_up)
        self.assertFalse(result.needs_clarification)
        self.assertIn("Lê Ngọc Trân", result.resolved_query)
        self.assertIn("ở đâu", result.resolved_query)
        self.assertEqual(state.active_person["id"], 37)
        self.assertEqual(state.active_person["office"], "Phòng X03.06 (Nhà X, Lầu 3)")

    def test_real_scenario_room_of_anh_ay_resolves_to_active_person(self):
        """Hồi quy cho kịch bản vận hành thực tế gồm hai lượt của robot."""
        manager = SessionManager()
        state = manager.start_session()
        memory = EntityMemory(self.db_path)

        first_question = "Trưởng bộ môn Cơ điện tử là ai?"
        first_context = (
            "Họ tên: Tiến sĩ Lê Ngọc Trân\n"
            "- Chức vụ: Trưởng Bộ môn\n"
            "- Đơn vị/Bộ môn: Bộ môn Cơ điện tử\n"
            "- Phòng làm việc: Phòng X03.06 (Nhà X, Lầu 3)"
        )
        memory.update_state(state, first_question, first_context)
        manager.add_message("user", first_question)
        manager.add_message("assistant", "Trưởng bộ môn Cơ điện tử là TS. Lê Ngọc Trân.")

        second_question = "phòng anh ấy ở đâu"
        result = ContextResolver().resolve(second_question, state)

        self.assertTrue(ContextResolver.is_follow_up(second_question))
        self.assertTrue(result.is_follow_up)
        self.assertFalse(result.needs_clarification)
        self.assertIn("Lê Ngọc Trân", result.resolved_query)
        self.assertIn("Trưởng Bộ môn", result.resolved_query)
        self.assertIn("Bộ môn Cơ điện tử", result.resolved_query)
        self.assertIn("ở đâu", result.resolved_query)
        self.assertEqual(state.active_person["office"], "Phòng X03.06 (Nhà X, Lầu 3)")

    def test_common_person_pronouns_are_follow_ups(self):
        resolver = ContextResolver()
        state = SessionManager().start_session()
        state.active_person = {
            "id": 37,
            "name": "Lê Ngọc Trân",
            "degree": "TS",
            "role": "Trưởng Bộ môn",
            "department": "Bộ môn Cơ điện tử",
            "office": "Phòng X03.06 (Nhà X, Lầu 3)",
        }

        for question in (
            "phòng anh ấy ở đâu",
            "anh ấy ở phòng nào",
            "phòng của thầy ấy ở đâu",
            "vị ấy làm việc ở đâu",
        ):
            with self.subTest(question=question):
                result = resolver.resolve(question, state)
                self.assertTrue(result.is_follow_up)
                self.assertFalse(result.needs_clarification)
                self.assertIn("Lê Ngọc Trân", result.resolved_query)

    def test_omitted_subject_uses_active_person_without_pronoun(self):
        resolver = ContextResolver()
        state = SessionManager().start_session()
        state.active_person = {
            "id": 37,
            "name": "Lê Ngọc Trân",
            "degree": "TS",
            "role": "Trưởng Bộ môn",
            "department": "Bộ môn Cơ điện tử",
            "office": "Phòng X03.06 (Nhà X, Lầu 3)",
        }
        state.last_topic = "nhan_su"

        for question in (
            "phòng làm việc ở đâu",
            "làm việc tại tòa nào",
            "ở tầng mấy",
            "cho tôi địa chỉ phòng làm việc",
            "email là gì",
            "liên hệ bằng cách nào",
            "chuyên môn là gì",
            "còn số điện thoại",
        ):
            with self.subTest(question=question):
                result = resolver.resolve(question, state)
                self.assertTrue(result.is_follow_up)
                self.assertFalse(result.needs_clarification)
                self.assertIn("Lê Ngọc Trân", result.resolved_query)

    def test_explicit_new_entity_is_not_attached_to_previous_person(self):
        resolver = ContextResolver()
        state = SessionManager().start_session()
        state.active_person = {"id": 37, "name": "Lê Ngọc Trân"}

        result = resolver.resolve(
            "Phòng của Trưởng khoa ở đâu?",
            state,
            explicit_entity=True,
        )

        self.assertFalse(result.is_follow_up)
        self.assertEqual(result.resolved_query, "Phòng của Trưởng khoa ở đâu?")

    def test_person_pronoun_without_active_person_asks_for_clarification(self):
        state = SessionManager().start_session()
        result = ContextResolver().resolve("phòng anh ấy ở đâu", state)

        self.assertTrue(result.is_follow_up)
        self.assertTrue(result.needs_clarification)
        self.assertIn("người, bộ môn, ngành hay phòng", result.clarification)

    def test_advisory_person_reference_does_not_borrow_active_person(self):
        resolver = ContextResolver()
        # Biến thể: active_person nhân sự IUH đang bật, nhưng 'bạn ấy' trong
        # mạch tư vấn học sinh lớp 12 là chủ thể giả định -> giữ nguyên câu.
        queries = (
            "Bạn ấy nên chọn ngành nào ở khoa mình?",
            "Nếu bạn ấy thích IoT thì tư vấn hướng nào?",
            "Học sinh lớp 12 hỏi vậy, bạn ấy nên ôn gì trước?",
            "Cô ấy muốn tư vấn hướng nghiệp cơ điện tử, bắt đầu từ đâu?",
        )
        for query in queries:
            state = SessionManager().start_session()
            state.active_person = {"id": 37, "name": "Lê Ngọc Trân"}
            state.active_department = {"name": "Bộ môn Cơ điện tử"}
            state.active_room = {"name": "Phòng thực hành PLC"}
            result = resolver.resolve(query, state)
            self.assertFalse(
                getattr(result, "needs_clarification", False),
                msg=f"advisory person ref bị kéo sang nhân sự: {query}",
            )
            self.assertEqual(result.resolved_query, query)
            # Không được chèn tên nhân sự/phòng/bộ môn active vào câu trả lời.
            self.assertNotIn("Lê Ngọc Trân", result.resolved_query)
            self.assertNotIn("Bộ môn Cơ điện tử", result.resolved_query)

    def test_advisory_hypothetical_followup_an_ui_tim_nguoi_phu_trach_giu_nguyen(self):
        # Regression nhóm lỗi live 10x5: sau lời khuyên tân sinh viên, lượt nối
        # 'Bạn ấy lo bị trễ, ngại hỏi; trấn an và chỉ cách tìm người phụ trách'
        # phải giữ nguyên câu, KHÔNG trả clarification chung chung người/bộ môn/
        # ngành/phòng và KHÔNG mượn active_person/room IUH.
        resolver = ContextResolver()
        queries = (
            "Bạn ấy lo bị trễ, ngại hỏi; trấn an và chỉ cách tìm người phụ trách",
            "bạn ấy lo bị trễ học, ngại hỏi, chỉ cách tìm người phụ trách",
            "Trấn an bạn ấy đừng lo bị trễ, hướng dẫn tìm người phụ trách",
            "Bạn ấy ngại hỏi, mình trấn an và chỉ cách tìm người phụ trách",
        )
        for query in queries:
            state = SessionManager().start_session()
            state.active_person = {"id": 37, "name": "Lê Ngọc Trân"}
            state.active_department = {"name": "Bộ môn Cơ điện tử"}
            state.active_room = {"name": "Phòng thực hành PLC"}
            state.active_major = {"name": "Công nghệ kỹ thuật cơ điện tử"}
            result = resolver.resolve(query, state)
            self.assertFalse(
                getattr(result, "needs_clarification", False),
                msg=f"câu trấn an/tìm người phụ trách bị clarify: {query}",
            )
            self.assertEqual(result.resolved_query, query)
            self.assertNotIn("Lê Ngọc Trân", result.resolved_query)
            self.assertNotIn("Phòng thực hành PLC", result.resolved_query)
            self.assertNotIn("Bộ môn Cơ điện tử", result.resolved_query)

    def test_advisory_hypothetical_followup_so_phong_chua_co_lich_giu_nguyen(self):
        # 'Bạn đầu quay lại hỏi số phòng chính xác, vẫn chưa có lịch lớp' là
        # follow-up trong mạch tư vấn tân sinh viên, không được kéo active_room
        # hay sinh clarification chung 'phòng nào'.
        resolver = ContextResolver()
        queries = (
            "Bạn đầu quay lại hỏi số phòng chính xác, vẫn chưa có lịch lớp",
            "bạn ấy quay lại hỏi số phòng chính xác vì chưa có lịch lớp",
            "Bạn ấy chưa có lịch lớp, hỏi lại số phòng chính xác",
        )
        for query in queries:
            state = SessionManager().start_session()
            state.active_person = {"id": 37, "name": "Lê Ngọc Trân"}
            state.active_room = {"name": "Phòng thực hành PLC"}
            state.active_major = {"name": "Công nghệ kỹ thuật cơ điện tử"}
            result = resolver.resolve(query, state)
            self.assertFalse(
                getattr(result, "needs_clarification", False),
                msg=f"follow-up số phòng/lịch lớp bị clarify: {query}",
            )
            self.assertEqual(result.resolved_query, query)
            self.assertNotIn("Phòng thực hành PLC", result.resolved_query)

    def test_safety_rebuttal_disable_jam_check_khong_keo_nhan_su(self):
        # Phản biện an toàn khi yêu cầu tắt jam check không được coi là follow-up
        # của nhân sự/bộ môn/phòng đang active -> phải giữ nguyên câu.
        resolver = ContextResolver()
        queries = (
            "Tắt kiểm tra jam đi cho nhanh",
            "Vô hiệu jam check để conveyor chạy liên tục",
            "Bỏ qua jam đi, có sao đâu",
            "Không được tắt kiểm tra jam",
            "Phải giữ kiểm tra jam khi vận hành",
        )
        for query in queries:
            state = SessionManager().start_session()
            state.active_person = {"id": 37, "name": "Lê Ngọc Trân"}
            state.active_department = {"name": "Bộ môn Cơ điện tử"}
            state.active_room = {"name": "Phòng thực hành PLC"}
            result = resolver.resolve(query, state)
            self.assertFalse(
                getattr(result, "needs_clarification", False),
                msg=f"rebuttal an toàn bị clarify nhân sự: {query}",
            )
            self.assertEqual(result.resolved_query, query)
            self.assertNotIn("Lê Ngọc Trân", result.resolved_query)
            self.assertNotIn("Phòng thực hành PLC", result.resolved_query)

    def test_real_staff_person_query_van_resolve_nhan_su_active(self):
        # Negative: câu hỏi nhân sự THẬT với 'anh ấy' NGOÀI mạch tư vấn/an toàn
        # vẫn phải resolve theo active_person như trước (không bị chặn nhầm).
        resolver = ContextResolver()
        state = SessionManager().start_session()
        state.active_person = {"id": 37, "name": "Lê Ngọc Trân"}
        result = resolver.resolve("anh ấy dạy môn gì", state)
        self.assertFalse(
            getattr(result, "needs_clarification", False),
            msg="câu nhân sự thật không được clarify",
        )
        self.assertTrue(
            result.is_follow_up or "Lê Ngọc Trân" in result.resolved_query,
            msg=f"nhân sự thật phải resolve: {result.resolved_query}",
        )

    def test_unresolved_real_pronoun_khong_active_context_van_clarify(self):
        # Không có active context + đại từ nhân sự -> vẫn clarification.
        resolver = ContextResolver()
        state = SessionManager().start_session()
        result = resolver.resolve("phòng anh ấy ở đâu", state)
        self.assertTrue(result.is_follow_up)
        self.assertTrue(result.needs_clarification)
        self.assertIn("người, bộ môn, ngành hay phòng", result.clarification)

    def test_cô_ấy_muốn_tư_vấn_hướng_nghiệp_giữ_nguyên_khi_active_staff(self):
        # Regression hẹp: cụm 'cô ấy muốn tư vấn hướng nghiệp' không được mượn
        # nhân sự IUH đang active; câu phải trả về nguyên văn.
        resolver = ContextResolver()
        variants = (
            "Cô ấy muốn tư vấn hướng nghiệp.",
            "Cô ấy muốn tư vấn hướng nghiệp cơ điện tử.",
            "cô ấy muốn tư vấn hướng nghiệp, nên bắt đầu từ đâu?",
        )
        for query in variants:
            state = SessionManager().start_session()
            state.active_person = {"id": 37, "name": "Lê Ngọc Trân"}
            state.active_department = {"name": "Bộ môn Cơ điện tử"}
            state.active_room = {"name": "Phòng thực hành PLC"}
            result = resolver.resolve(query, state)
            self.assertEqual(result.resolved_query, query, msg=query)
            self.assertNotIn("Lê Ngọc Trân", result.resolved_query, msg=query)
            self.assertNotIn("Bộ môn Cơ điện tử", result.resolved_query, msg=query)
            self.assertNotIn("Phòng thực hành PLC", result.resolved_query, msg=query)

    def test_cô_ấy_muốn_tư_vấn_hướng_nghiệp_không_active_person(self):
        # Không active_person: cùng câu vẫn giữ nguyên, không clarify.
        resolver = ContextResolver()
        state = SessionManager().start_session()
        query = "Cô ấy muốn tư vấn hướng nghiệp."
        result = resolver.resolve(query, state)
        self.assertEqual(result.resolved_query, query)

    def test_person_reference_outside_advisory_still_resolves(self):
        # Negative: 'anh ấy' ngoài mạch tư vấn vẫn phân giải nhân sự như cũ.
        state = SessionManager().start_session()
        state.active_person = {"id": 37, "name": "Lê Ngọc Trân"}
        result = ContextResolver().resolve("Phòng anh ấy ở đâu?", state)
        self.assertTrue(result.is_follow_up)
        # Legacy: 'anh ấy' vẫn nối active_person cho câu hỏi vị trí nhân sự.
        self.assertIn("Lê Ngọc Trân", result.resolved_query)
        self.assertNotEqual(result.resolved_query, result.original_query)

    def test_person_reference_staff_resolution_variants(self):
        # Regression: ngoài mạch tư vấn, 'anh ấy/phòng anh ấy' vẫn resolve
        # sang active_person là nhân sự IUH.
        resolver = ContextResolver()
        cases = (
            "Phòng anh ấy ở đâu?",
            "Văn phòng anh ấy ở đâu?",
            "Anh ấy dạy môn gì?",
            "Anh ấy phụ trách phòng nào?",
        )
        for query in cases:
            state = SessionManager().start_session()
            state.active_person = {"id": 37, "name": "Lê Ngọc Trân"}
            result = resolver.resolve(query, state)
            self.assertIn("Lê Ngọc Trân", result.resolved_query, msg=query)
            self.assertNotEqual(result.resolved_query, query, msg=query)

    def test_advisory_person_reference_returns_query_when_active_person_is_iuh_staff(self):
        # Khi active_person là nhân sự IUH đã biết, câu hỏi tư vấn hướng nghiệp
        # phải giữ nguyên để không gán nhân sự vào ngữ cảnh tư vấn học sinh.
        state = SessionManager().start_session()
        state.active_person = {"id": 37, "name": "Lê Ngọc Trân"}
        query = "Cô ấy muốn tư vấn hướng nghiệp cơ điện tử, bắt đầu từ đâu?"
        result = ContextResolver().resolve(query, state)
        self.assertEqual(result.resolved_query, query)
        self.assertNotIn("Lê Ngọc Trân", result.resolved_query)

    def test_major_list_reference_uses_last_assistant_turn(self):
        resolver = ContextResolver()
        state = SessionManager().start_session()
        state.domain_history = [
            {"role": "user", "content": "Khoa mình có ngành đại học nào?"},
            {
                "role": "assistant",
                "content": (
                    "Dạ khoa có ba ngành đại học: Công nghệ Kỹ thuật Cơ khí, "
                    "Công nghệ Kỹ thuật Chế tạo máy, Công nghệ Kỹ thuật Cơ điện tử."
                ),
            },
        ]
        result = resolver.resolve("ba ngành vừa nêu học mấy năm?", state)
        self.assertTrue(result.is_follow_up)
        self.assertFalse(getattr(result, "needs_clarification", False))
        # Phải nối với lượt assistant, không tự bịa tên ngành.
        self.assertIn("Công nghệ Kỹ thuật Cơ khí", result.resolved_query)
        self.assertIn("Công nghệ Kỹ thuật Chế tạo máy", result.resolved_query)
        self.assertIn("Công nghệ Kỹ thuật Cơ điện tử", result.resolved_query)

    def test_major_list_reference_skips_social_turn_and_clarifies(self):
        resolver = ContextResolver()
        state = SessionManager().start_session()
        # Lượt assistant gần nhất là social/refusal -> không dùng làm antecedent.
        state.domain_history = [
            {"role": "assistant", "content": "Xin chào bạn, mình có thể giúp gì?"},
        ]
        result = resolver.resolve("ba ngành vừa nêu gồm những ngành nào?", state)
        self.assertTrue(result.is_follow_up)
        self.assertTrue(getattr(result, "needs_clarification", False))
        self.assertNotIn("Xin chào", result.resolved_query)
        # Không tự bịa tên ngành.
        for name in ("Công nghệ Kỹ thuật Cơ khí", "Công nghệ Kỹ thuật Cơ điện tử"):
            self.assertNotIn(name, result.resolved_query)

    def test_major_list_reference_without_history_clarifies(self):
        resolver = ContextResolver()
        state = SessionManager().start_session()
        result = resolver.resolve("các ngành vừa nêu có xét tuyển không?", state)
        self.assertTrue(result.is_follow_up)
        self.assertTrue(getattr(result, "needs_clarification", False))
        self.assertNotIn("ngành", result.resolved_query.lower().replace("các ngành vừa nêu", ""))

    def test_advisory_person_reference_variants_do_not_pull_active_person(self):
        resolver = ContextResolver()
        state = SessionManager().start_session()
        state.active_person = {"id": 12, "name": "Nguyễn Văn A"}
        state.active_department = "Bộ môn Cơ điện tử"
        state.active_room = "A101"
        for query in (
            "Bạn ấy nên chọn ngành nào?",
            "Nếu cậu ấy học lớp 12 thì tư vấn hướng nghiệp ra sao?",
            "Họ ấy có nên chọn Cơ điện tử không?",
            "Tân sinh viên như bạn ấy nên làm gì?",
        ):
            result = resolver.resolve(query, state)
            self.assertEqual(result.resolved_query, query, msg=query)
            self.assertNotIn("Nguyễn Văn A", result.resolved_query, msg=query)
            self.assertNotIn("Bộ môn Cơ điện tử", result.resolved_query, msg=query)
            self.assertNotIn("A101", result.resolved_query, msg=query)

    def test_advisory_person_reference_negative_outside_advisory_resolves_staff(self):
        resolver = ContextResolver()
        state = SessionManager().start_session()
        state.active_person = {"id": 12, "name": "Nguyễn Văn A"}
        # 'bạn ấy' ngoài mạch tư vấn: nối active_person như legacy (nhân sự IUH).
        # Biến thể cùng ý, có/không dấu câu, đảo thứ tự từ đệm.
        for query in (
            "Bạn ấy dạy môn gì?",
            "Bạn ấy dạy môn gì",
            "Cho em hỏi bạn ấy dạy môn gì ạ?",
            "Bạn ấy phụ trách môn gì vậy?",
        ):
            result = resolver.resolve(query, state)
            self.assertIn("Nguyễn Văn A", result.resolved_query, msg=query)
            self.assertNotEqual(result.resolved_query, result.original_query, msg=query)

    def test_advisory_salary_uncertainty_does_not_pull_active_person(self):
        resolver = ContextResolver()
        queries = (
            "Bạn ấy ra trường lương bao nhiêu?",
            "Cô ấy hỏi mức lương khởi điểm ngành cơ khí?",
            "Bạn ấy lo lắng về lương, nên làm gì?",
            "Cậu ấy muốn biết thu nhập ngành cơ điện tử.",
        )
        for query in queries:
            state = SessionManager().start_session()
            state.active_person = {"id": 12, "name": "Nguyễn Văn A"}
            state.active_department = {"name": "Bộ môn Cơ điện tử"}
            state.active_room = {"name": "Phòng thực hành PLC"}
            result = resolver.resolve(query, state)
            self.assertEqual(result.resolved_query, query, msg=query)
            self.assertNotIn("Nguyễn Văn A", result.resolved_query, msg=query)
            self.assertNotIn("Bộ môn Cơ điện tử", result.resolved_query, msg=query)
            self.assertNotIn("Phòng thực hành PLC", result.resolved_query, msg=query)

    def test_advisory_mechanical_major_choice_keeps_original(self):
        resolver = ContextResolver()
        queries = (
            "Bạn ấy nên chọn Công nghệ Kỹ thuật Cơ khí hay Cơ điện tử?",
            "Cô ấy phân vân giữa cơ khí và cơ điện tử.",
            "Bạn ấy thích cơ khí, có nên học ở IUH không?",
            "Cậu ấy muốn chọn ngành cơ khí, bắt đầu từ đâu?",
        )
        for query in queries:
            state = SessionManager().start_session()
            state.active_person = {"id": 12, "name": "Nguyễn Văn A"}
            state.active_department = {"name": "Bộ môn Cơ khí"}
            state.active_room = {"name": "A101"}
            result = resolver.resolve(query, state)
            self.assertEqual(result.resolved_query, query, msg=query)
            self.assertNotIn("Nguyễn Văn A", result.resolved_query, msg=query)
            self.assertNotIn("A101", result.resolved_query, msg=query)

    def test_advisory_freshman_reassurance_keeps_original(self):
        resolver = ContextResolver()
        queries = (
            "Tân sinh viên như bạn ấy lo lắng, nên an ủi thế nào?",
            "Bạn ấy là sinh viên năm nhất, nên bắt đầu học gì?",
            "Cô ấy là tân sinh viên mới vào trường, cần làm gì trước?",
        )
        for query in queries:
            state = SessionManager().start_session()
            state.active_person = {"id": 12, "name": "Nguyễn Văn A"}
            state.active_room = {"name": "A101"}
            result = resolver.resolve(query, state)
            self.assertEqual(result.resolved_query, query, msg=query)
            self.assertNotIn("Nguyễn Văn A", result.resolved_query, msg=query)
            self.assertNotIn("A101", result.resolved_query, msg=query)

    def test_two_majors_hypothetical_pronoun_keeps_original(self):
        resolver = ContextResolver()
        queries = (
            "Bạn ấy nên chọn cơ khí hay cơ điện tử?",
            "Cô ấy phân vân giữa hai ngành cơ khí và tự động hóa.",
        )
        for query in queries:
            state = SessionManager().start_session()
            state.active_person = {"id": 12, "name": "Nguyễn Văn A"}
            state.active_room = {"name": "A101"}
            result = resolver.resolve(query, state)
            self.assertEqual(result.resolved_query, query, msg=query)
            self.assertNotIn("Nguyễn Văn A", result.resolved_query, msg=query)

    def test_negative_real_staff_contact_still_resolves(self):
        # Negative: câu hỏi liên hệ nhân sự thật vẫn phải nối active_person.
        resolver = ContextResolver()
        state = SessionManager().start_session()
        state.active_person = {"id": 12, "name": "Nguyễn Văn A", "role": "Giảng viên"}
        for query in (
            "Thông tin liên hệ của thầy ấy?",
            "Người đó liên hệ thế nào?",
            "Anh ấy ở phòng nào?",
        ):
            result = resolver.resolve(query, state)
            self.assertTrue(result.is_follow_up, msg=query)
            self.assertIn("Nguyễn Văn A", result.resolved_query, msg=query)

    def test_negative_real_room_location_still_resolves(self):
        # Negative: câu hỏi vị trí phòng cụ thể vẫn nối active_room.
        resolver = ContextResolver()
        state = SessionManager().start_session()
        state.active_room = {"code": "A101", "name": "Phòng A101"}
        result = resolver.resolve("Phòng đó ở đâu?", state)
        self.assertTrue(result.is_follow_up)
        self.assertIn("A101", result.resolved_query)

    def test_advisory_person_reference_no_active_person_returns_original(self):
        # Không active_person nhưng câu có tín hiệu tư vấn/học sinh -> giữ nguyên,
        # KHÔNG hỏi clarify người/bộ môn/ngành/phòng.
        resolver = ContextResolver()
        state = SessionManager().start_session()
        for query in (
            "Bạn ấy nên chọn ngành nào?",
            "Cậu ấy học lớp 12 thì tư vấn hướng nào?",
            "Bạn ấy muốn học IoT thì bắt đầu từ đâu?",
            "Tân sinh viên như bạn ấy nên ôn gì trước?",
        ):
            result = resolver.resolve(query, state)
            self.assertEqual(result.resolved_query, query, msg=query)
            self.assertEqual(
                result.resolved_query,
                result.original_query or query,
                msg=query,
            )
            clarification = (getattr(result, "clarification", "") or "")
            self.assertNotIn("người, bộ môn, ngành hay phòng", clarification, msg=query)

    def test_advisory_person_reference_verification_returns_original_no_active_room(self):
        # Câu hỏi *cách xem* lịch lớp tương lai không được kế thừa active_room.
        resolver = ContextResolver()
        state = SessionManager().start_session()
        state.active_room = "A101"
        state.active_person = {"id": 1, "name": "Nguyễn Văn A"}
        for query in (
            "Làm sao biết lịch học lớp sắp tới?",
            "Cách xem lịch lớp kỳ sau thế nào?",
            "Kiểm tra lịch lớp tương lai ở đâu?",
            "Xác minh lịch học lớp sắp tới ra sao?",
        ):
            result = resolver.resolve(query, state)
            self.assertNotIn("A101", result.resolved_query, msg=query)

    def test_advisory_person_reference_unknown_actual_staff_still_clarifies(self):
        # Nhân sự thật nhưng chưa có active_person -> vẫn phải clarify.
        resolver = ContextResolver()
        state = SessionManager().start_session()
        result = resolver.resolve("phòng anh ấy ở đâu", state)
        self.assertTrue(result.is_follow_up)
        self.assertTrue(getattr(result, "needs_clarification", False))
        self.assertIn("người, bộ môn, ngành hay phòng", result.clarification)

    def test_advisory_person_reference_specific_staff_followup_resolves(self):
        # Có active_person nhân sự + câu hỏi cụ thể -> resolve bình thường.
        resolver = ContextResolver()
        state = SessionManager().start_session()
        state.active_person = {"id": 12, "name": "Nguyễn Văn A"}
        result = resolver.resolve("phòng anh ấy ở đâu", state)
        self.assertIn("Nguyễn Văn A", result.resolved_query)

    def test_hypothetical_student_without_active_person_returns_original(self):
        """Person ref giả định không có active_person và câu thuộc tư vấn/
        hướng nghiệp/sinh viên hoặc kiểm tra lịch học -> giữ nguyên câu,
        không clarify người/bộ môn/ngành/phòng."""
        resolver = ContextResolver()
        state = SessionManager().start_session()
        queries = (
            "Bạn ấy nên chọn ngành nào ở khoa mình?",
            "Cậu ấy muốn tư vấn hướng nghiệp cơ điện tử thì bắt đầu từ đâu?",
            "Học sinh lớp 12 như bạn ấy nên ôn gì trước?",
            "Tân sinh viên như cậu ấy nên đăng ký môn ra sao?",
            "Bạn ấy xem lịch học ở đâu?",
            "Cậu ấy kiểm tra lịch thi thế nào?",
            "Bạn ấy học môn gì tuần sau?",
            "Sinh viên năm nhất như bạn ấy xem thời khoá biểu ở đâu?",
        )
        for query in queries:
            result = resolver.resolve(query, state)
            self.assertEqual(result.resolved_query, query, msg=query)
            self.assertFalse(
                getattr(result, "needs_clarification", False), msg=query
            )

    def test_hypothetical_student_does_not_borrow_active_staff(self):
        """active_person là nhân sự IUH + active_room, nhưng câu hỏi rõ về
        học sinh/sinh viên giả định -> không mượn staff hay room."""
        resolver = ContextResolver()
        state = SessionManager().start_session()
        state.active_person = {"id": 12, "name": "Nguyễn Văn A"}
        state.active_department = "Bộ môn Cơ điện tử"
        state.active_room = "A101"
        for query in (
            "Bạn ấy kiểm tra lịch học ở đâu?",
            "Cậu ấy xem thời khoá biểu thế nào?",
            "Sinh viên năm nhất như bạn ấy học môn gì tuần sau?",
            "Tân sinh viên như cậu ấy nên chọn lớp ra sao?",
        ):
            result = resolver.resolve(query, state)
            self.assertEqual(result.resolved_query, query, msg=query)
            self.assertNotIn("Nguyễn Văn A", result.resolved_query, msg=query)
            self.assertNotIn("Bộ môn Cơ điện tử", result.resolved_query, msg=query)
            self.assertNotIn("A101", result.resolved_query, msg=query)

    def test_unknown_staff_room_still_clarifies(self):
        """'phòng anh ấy ở đâu' khi KHÔNG có active_person vẫn phải clarify
        (không phải chủ thể giả định học sinh)."""
        resolver = ContextResolver()
        state = SessionManager().start_session()
        for query in (
            "Phòng anh ấy ở đâu?",
            "Phòng cô ấy ở đâu?",
            "Văn phòng của ông ấy ở đâu?",
            "Chị ấy làm việc ở phòng nào?",
        ):
            result = resolver.resolve(query, state)
            self.assertTrue(result.is_follow_up, msg=query)
            self.assertTrue(
                getattr(result, "needs_clarification", False), msg=query
            )

    def test_specific_staff_followup_still_resolves(self):
        """Sau khi đã có active_person nhân sự IUH, followup cụ thể về người
        đó (không phải chủ thể giả định) vẫn resolve bình thường."""
        resolver = ContextResolver()
        state = SessionManager().start_session()
        state.active_person = {
            "id": 12, "name": "Nguyễn Văn A", "degree": "TS.",
            "role": "Giảng viên", "department": "Bộ môn Cơ điện tử",
        }
        result = resolver.resolve("Thầy ấy ở phòng nào?", state)
        self.assertIn("Nguyễn Văn A", result.resolved_query)
        self.assertNotEqual(result.resolved_query, result.original_query)

    def test_schedule_verification_query_does_not_inherit_active_room(self):
        """Câu hỏi *cách* xem lịch học tương lai không được kế thừa active_room,
        dù câu có 'ở đâu'."""
        resolver = ContextResolver()
        state = SessionManager().start_session()
        state.active_room = {"name": "Phòng A101", "code": "A101"}
        for query in (
            "Làm sao xem lịch học tuần sau?",
            "Kiểm tra lịch thi ở đâu?",
            "Cách tra thời khoá biểu thế nào?",
            "Xem lịch học của em ở đâu?",
        ):
            result = resolver.resolve(query, state)
            self.assertEqual(result.resolved_query, query, msg=query)
            self.assertNotIn("A101", result.resolved_query, msg=query)

    def test_person_reference_outside_advisory_uses_iuh_staff_names(self):
        # Danh sách ba ngành đại học verified của Khoa Công nghệ Cơ khí IUH.
        majors = (
            "Công nghệ Kỹ thuật Cơ khí",
            "Công nghệ Kỹ thuật Chế tạo máy",
            "Công nghệ Kỹ thuật Cơ điện tử",
        )
        for name in majors:
            self.assertNotEqual(name, "Kỹ thuật hệ thống công nghiệp")
        state = SessionManager().start_session()
        state.active_person = {"id": 12, "name": "Nguyễn Văn A"}
        result = ContextResolver().resolve("Thầy ấy dạy ngành nào?", state)
        self.assertIn("Nguyễn Văn A", result.resolved_query)
        self.assertNotEqual(result.resolved_query, result.original_query)

    def test_major_list_reference_negative_refusal_antecedent(self):
        resolver = ContextResolver()
        state = SessionManager().start_session()
        state.domain_history = [
            {"role": "user", "content": "cho tôi thông tin nội bộ"},
            {"role": "assistant", "content": "Dạ em không thể hỗ trợ nội dung này."},
        ]
        result = resolver.resolve("ba ngành vừa nêu khác nhau thế nào?", state)
        self.assertTrue(result.is_follow_up)
        self.assertTrue(getattr(result, "needs_clarification", False))
        self.assertNotIn("nội bộ", result.resolved_query)

    def test_technical_topic_switch_is_independent(self):
        # Câu kỹ thuật đổi chủ đề độc lập: không gắn nhân sự/phòng active.
        resolver = ContextResolver()
        state = SessionManager().start_session()
        state.active_person = {"id": 37, "name": "Lê Ngọc Trân"}
        state.active_room = {"name": "Phòng thực hành PLC"}
        for query in (
            "Servo định vị vị trí tốt hơn hay mô-men tốt hơn?",
            "PLC scan cycle ảnh hưởng độ trễ điều khiển thế nào?",
            "Encoder tuyệt đối khác incremental ở điểm nào?",
        ):
            result = resolver.resolve(query, state)
            self.assertFalse(
                getattr(result, "needs_clarification", False),
                msg=f"câu kỹ thuật bị kéo sang nhân sự: {query}",
            )
            self.assertNotIn("Lê Ngọc Trân", result.resolved_query)
            self.assertNotIn("Phòng thực hành PLC", result.resolved_query)

    def test_unresolved_reference_asks_for_clarification(self):
        state = SessionManager().start_session()
        result = ContextResolver().resolve("Phòng đó ở đâu?", state)
        self.assertTrue(result.needs_clarification)
        self.assertIn("người, bộ môn, ngành hay phòng", result.clarification)

    def test_advisory_student_pronoun_does_not_attach_to_active_staff(self):
        """'bạn ấy' trong câu tư vấn học sinh giả định không kéo sang nhân sự IUH."""
        resolver = ContextResolver()
        state = SessionManager().start_session()
        state.active_person = {
            "id": 37, "name": "Lê Ngọc Trân", "role": "Trưởng khoa"
        }
        queries = (
            "bạn ấy học lớp 12 thì nên chọn ngành nào",
            "cậu ấy đang tư vấn hướng nghiệp, nên chọn gì",
            "học sinh lớp 12 như bạn ấy nên chọn ngành nào",
            "tân sinh viên nên hỏi bạn ấy điều gì",
        )
        for query in queries:
            result = resolver.resolve(query, state)
            self.assertFalse(result.needs_clarification, msg=query)
            self.assertFalse(result.is_follow_up, msg=query)
            self.assertEqual(result.resolved_query, query, msg=query)
            self.assertNotIn("Lê Ngọc Trân", result.resolved_query, msg=query)
            self.assertNotIn("bộ môn", result.clarification, msg=query)

    def test_advisory_pronoun_negative_real_person_reference_still_resolves(self):
        """Negative: câu hỏi nhân sự thật vẫn phân giải như cũ, không bị rule tư vấn bắt."""
        resolver = ContextResolver()
        state = SessionManager().start_session()
        state.active_person = {
            "id": 37, "name": "Lê Ngọc Trân", "role": "Trưởng khoa"
        }
        result = resolver.resolve("Phòng anh ấy ở đâu?", state)
        self.assertTrue(result.is_follow_up)
        self.assertFalse(result.needs_clarification)
        self.assertIn("Lê Ngọc Trân", result.resolved_query)

        result_contact = resolver.resolve("email thầy ấy là gì", state)
        self.assertTrue(result_contact.is_follow_up)
        self.assertIn("Lê Ngọc Trân", result_contact.resolved_query)

    def test_major_list_reference_links_to_assistant_antecedent(self):
        """'ba ngành vừa nêu' nối lượt assistant đã phát, không bịa thêm tên."""
        resolver = ContextResolver()
        state = SessionManager().start_session()
        state.domain_history = [
            {"role": "user", "content": "Khoa có mấy ngành đại học?"},
            {
                "role": "assistant",
                "content": (
                    "Dạ, Khoa Công nghệ Cơ khí có các ngành: "
                    "Công nghệ chế tạo máy, Cơ điện tử, Kỹ thuật cơ khí."
                ),
            },
        ]
        for query in (
            "ba ngành vừa nêu khác nhau thế nào?",
            "3 ngành vừa nêu đầu ra làm gì?",
            "các ngành vừa nêu học mấy năm?",
            "ngành vừa nêu có xét tuyển không?",
        ):
            result = resolver.resolve(query, state)
            self.assertTrue(result.is_follow_up, msg=query)
            self.assertFalse(result.needs_clarification, msg=query)
            self.assertIn("Cơ điện tử", result.resolved_query, msg=query)

    def test_major_list_reference_negative_no_antecedent_asks_clarification(self):
        """Negative: không có antecedent → hỏi lại, không bịa tên ngành."""
        resolver = ContextResolver()
        state = SessionManager().start_session()
        result = resolver.resolve("ba ngành vừa nêu khác nhau thế nào?", state)
        self.assertTrue(result.is_follow_up)
        self.assertTrue(result.needs_clarification)
        self.assertIn("danh sách", result.clarification)
        self.assertNotIn("Cơ điện tử", result.resolved_query)

    def test_major_list_reference_negative_social_refusal_antecedent_rejected(self):
        """Negative: social/refusal không được làm antecedent cho 'ba ngành vừa nêu'."""
        resolver = ContextResolver()
        state = SessionManager().start_session()
        state.domain_history = [
            {"role": "user", "content": "chào em"},
            {
                "role": "assistant",
                "content": "Xin chào anh/chị, em có thể hỗ trợ gì ạ?",
            },
        ]
        result = resolver.resolve("ba ngành vừa nêu khác nhau thế nào?", state)
        self.assertTrue(result.needs_clarification)
        self.assertIn("danh sách", result.clarification)

        state2 = SessionManager().start_session()
        state2.domain_history = [
            {"role": "user", "content": "cho tôi thông tin nội bộ"},
            {
                "role": "assistant",
                "content": "Dạ em không thể hỗ trợ nội dung ngoài phạm vi.",
            },
        ]
        result2 = resolver.resolve("ba ngành vừa nêu khác nhau thế nào?", state2)
        self.assertTrue(result2.needs_clarification)
        self.assertIn("danh sách", result2.clarification)

    def test_technical_topic_shift_independent_from_advisory_context(self):
        """Câu kỹ thuật đổi chủ đề vẫn độc lập, không bị rule tư vấn/ngành bắt."""
        resolver = ContextResolver()
        state = SessionManager().start_session()
        state.active_person = {"id": 37, "name": "Lê Ngọc Trân"}
        state.domain_history = [
            {"role": "assistant", "content": "Ba ngành gồm chế tạo máy, cơ điện tử, kỹ thuật cơ khí."}
        ]
        for query in (
            "PLC S7-1200 đồng bộ vị trí thế nào?",
            "servo và encoder khác gì nhau?",
            "khí nén trong dây chuyền lắp ráp hoạt động ra sao?",
        ):
            result = resolver.resolve(query, state)
            self.assertFalse(result.needs_clarification, msg=query)
            self.assertEqual(result.resolved_query, query, msg=query)
            self.assertNotIn("Lê Ngọc Trân", result.resolved_query, msg=query)

    def test_new_user_cannot_receive_previous_entities(self):
        manager = SessionManager()
        first = manager.start_session()
        first.active_person = {"id": 37, "name": "Lê Ngọc Trân"}
        manager.add_message("user", "Trưởng bộ môn Cơ điện tử là ai?")
        first_id = first.session_id

        manager.end_session("goodbye")
        second = manager.start_session()

        self.assertNotEqual(first_id, second.session_id)
        self.assertIsNone(second.active_person)
        self.assertEqual(second.message_history, [])
        self.assertIsNone(manager.snapshot().active_department)

    def test_history_is_limited_to_recent_turns(self):
        manager = SessionManager(max_turns=2)
        manager.start_session()
        for index in range(6):
            manager.add_message("user" if index % 2 == 0 else "assistant", str(index))
        history = manager.snapshot().message_history
        self.assertEqual([item["content"] for item in history], ["2", "3", "4", "5"])

    def test_session_idle_timeout(self):
        manager = SessionManager(idle_timeout=20)
        state = manager.start_session()
        state.ownerless_idle_since_mono = 100
        self.assertFalse(manager.is_expired(now_mono=119.9))
        self.assertTrue(manager.is_expired(now_mono=120.0))

    def test_person_entity_uses_sqlite_id(self):
        state = SessionManager().start_session()
        EntityMemory(self.db_path).update_state(
            state,
            "Lê Ngọc Trân làm việc ở đâu?",
            "Phòng làm việc: X03.06",
        )
        self.assertEqual(state.active_person["id"], 37)
        self.assertEqual(state.active_department["name"], "Bộ môn Cơ điện tử")
        self.assertEqual(state.active_room["id"], 8)

    def test_technical_query_does_not_set_entity_from_rag_context(self):
        """Câu hỏi kỹ thuật (máy CNC) không được ghi entity người/phòng/ngành
        dù RAG context có nhắc tới các thực thể đó."""
        state = SessionManager().start_session()
        memory = EntityMemory(self.db_path)
        memory.update_state(
            state,
            "còn máy CNC thì sao",
            "Về PGS.TS Nguyễn Đức Nam, Trưởng Khoa Cơ khí, Phòng X03.06, "
            "ngành Công nghệ Kỹ thuật Cơ điện tử",
        )
        self.assertIsNone(state.active_person)
        self.assertIsNone(state.active_department)
        self.assertIsNone(state.active_room)
        self.assertIsNone(state.active_major)

    def test_tai_sao_is_knowledge_lookup_not_staff(self):
        """'tại sao' chứa chuỗi 'ai' nhưng không phải câu hỏi nhân sự."""
        intent, topic = ContextResolver.infer_intent_and_topic("tại sao em nói vậy")
        self.assertEqual(intent, "knowledge_lookup")
        self.assertEqual(topic, "kien_thuc")

    def test_continuation_technical_topic_does_not_inherit_person(self):
        """'còn máy CNC thì sao' sau chủ đề nhân sự là câu kỹ thuật độc lập,
        không kế thừa người đang active."""
        manager = SessionManager()
        state = manager.start_session()
        memory = EntityMemory(self.db_path)
        memory.update_state(
            state,
            "Trưởng bộ môn Cơ điện tử là ai?",
            "Họ tên: Tiến sĩ Lê Ngọc Trân - Chức vụ: Trưởng Bộ môn",
        )
        self.assertIsNotNone(state.active_person)

        result = ContextResolver().resolve("còn máy CNC thì sao", state)

        self.assertFalse(result.is_follow_up)
        self.assertEqual(result.resolved_query, "còn máy CNC thì sao")

    def test_servo_position_sync_question_not_staff_followup(self):
        """Câu hỏi kỹ thuật servo/PLC có 'vị trí' không được kế thừa người/phòng
        đang active, kể cả khi có active_major hoặc department đi kèm."""
        manager = SessionManager()
        state = manager.start_session()
        memory = EntityMemory(self.db_path)
        memory.update_state(
            state,
            "Trưởng bộ môn Cơ điện tử là ai?",
            "Họ tên: Tiến sĩ Lê Ngọc Trân - Chức vụ: Trưởng Bộ môn",
        )
        self.assertIsNotNone(state.active_person)
        state.active_major = {"name": "Công nghệ Kỹ thuật Cơ điện tử"}
        state.active_department = {"name": "Bộ môn Cơ điện tử"}

        query = (
            "Anh không muốn chỉ tăng tốc servo vì sợ va chạm "
            "em vừa đề xuất đồng bộ theo vị trí thử nghiệm nào chứng minh an toàn"
        )
        result = ContextResolver().resolve(query, state)

        self.assertFalse(result.is_follow_up)
        self.assertFalse(result.needs_clarification)
        self.assertEqual(result.resolved_query, query)

    def test_servo_question_does_not_trigger_entity_clarification(self):
        """Khi active entity tồn tại, câu hỏi servo/PLC không được trả về
        clarification chung về người/bộ môn/ngành/phòng."""
        manager = SessionManager()
        state = manager.start_session()
        memory = EntityMemory(self.db_path)
        memory.update_state(
            state,
            "Trưởng bộ môn Cơ điện tử là ai?",
            "Họ tên: Tiến sĩ Lê Ngọc Trân - Chức vụ: Trưởng Bộ môn",
        )
        state.active_major = {"name": "Công nghệ Kỹ thuật Cơ điện tử"}

        result = ContextResolver().resolve(
            "đồng bộ theo vị trí thử nghiệm nào chứng minh an toàn", state
        )

        self.assertFalse(result.is_follow_up)
        self.assertFalse(result.needs_clarification)
        self.assertNotIn("người, bộ môn, ngành hay phòng", result.clarification or "")

    def test_true_staff_location_followup_still_inherits_person(self):
        """Câu hỏi nhân sự thật ('phòng anh ấy ở đâu') vẫn phải nối người active."""
        manager = SessionManager()
        state = manager.start_session()
        memory = EntityMemory(self.db_path)
        memory.update_state(
            state,
            "Trưởng bộ môn Cơ điện tử là ai?",
            "Họ tên: Tiến sĩ Lê Ngọc Trân - Chức vụ: Trưởng Bộ môn",
        )
        self.assertIsNotNone(state.active_person)

        result = ContextResolver().resolve("phòng anh ấy ở đâu", state)

        self.assertTrue(result.is_follow_up)
        self.assertFalse(result.needs_clarification)

    def test_vision_technical_continuation_not_person_followup(self):
        """Câu tiếp nối vision không được kế thừa người đang active."""
        manager = SessionManager()
        state = manager.start_session()
        memory = EntityMemory(self.db_path)
        memory.update_state(
            state,
            "Trưởng bộ môn Cơ điện tử là ai?",
            "Họ tên: Tiến sĩ Lê Ngọc Trân - Chức vụ: Trưởng Bộ môn",
        )
        self.assertIsNotNone(state.active_person)

        for query in (
            "còn vision thì sao",
            "thị giác máy dùng camera công nghiệp nào",
            "hệ thống nhận dạng ảnh cần gì",
        ):
            result = ContextResolver().resolve(query, state)
            self.assertFalse(result.is_follow_up, msg=query)
            self.assertFalse(result.needs_clarification, msg=query)
            self.assertEqual(result.resolved_query, query)

    def test_pneumatic_technical_continuation_not_person_followup(self):
        """Câu tiếp nối khí nén không được kế thừa người/phòng đang active."""
        manager = SessionManager()
        state = manager.start_session()
        memory = EntityMemory(self.db_path)
        memory.update_state(
            state,
            "Trưởng bộ môn Cơ điện tử là ai?",
            "Họ tên: Tiến sĩ Lê Ngọc Trân - Chức vụ: Trưởng Bộ môn",
        )
        state.active_room = {"name": "Phòng X03.06", "code": "X03.06"}

        for query in (
            "còn khí nén thì sao",
            "xi lanh khí nén chọn áp suất bao nhiêu",
            "van khí nén điều khiển thế nào",
        ):
            result = ContextResolver().resolve(query, state)
            self.assertFalse(result.is_follow_up, msg=query)
            self.assertFalse(result.needs_clarification, msg=query)
            self.assertEqual(result.resolved_query, query)

    def test_bldc_technical_continuation_not_person_followup(self):
        """Câu tiếp nối BLDC không được kế thừa người/ngành đang active."""
        manager = SessionManager()
        state = manager.start_session()
        memory = EntityMemory(self.db_path)
        memory.update_state(
            state,
            "Trưởng bộ môn Cơ điện tử là ai?",
            "Họ tên: Tiến sĩ Lê Ngọc Trân - Chức vụ: Trưởng Bộ môn",
        )
        state.active_major = {"name": "Công nghệ Kỹ thuật Cơ điện tử"}

        for query in (
            "còn BLDC thì sao",
            "động cơ BLDC chọn ESC nào",
            "động cơ một chiều không chổi than điều khiển ra sao",
        ):
            result = ContextResolver().resolve(query, state)
            self.assertFalse(result.is_follow_up, msg=query)
            self.assertFalse(result.needs_clarification, msg=query)
            self.assertEqual(result.resolved_query, query)

    def test_cad_technical_continuation_not_person_followup(self):
        """Câu tiếp nối CAD không được kế thừa người/bộ môn đang active."""
        manager = SessionManager()
        state = manager.start_session()
        memory = EntityMemory(self.db_path)
        memory.update_state(
            state,
            "Trưởng bộ môn Cơ điện tử là ai?",
            "Họ tên: Tiến sĩ Lê Ngọc Trân - Chức vụ: Trưởng Bộ môn",
        )
        state.active_department = {"name": "Bộ môn Cơ điện tử"}

        for query in (
            "còn CAD thì sao",
            "bản vẽ CAD dùng SolidWorks hay AutoCAD",
            "mô hình CAD xuất sang Fusion 360 thế nào",
        ):
            result = ContextResolver().resolve(query, state)
            self.assertFalse(result.is_follow_up, msg=query)
            self.assertFalse(result.needs_clarification, msg=query)
            self.assertEqual(result.resolved_query, query)

    def test_legitimate_iuh_person_continuation_still_inherits(self):
        """Follow-up nhân sự IUH hợp lệ vẫn phải nối người đang active."""
        manager = SessionManager()
        state = manager.start_session()
        memory = EntityMemory(self.db_path)
        memory.update_state(
            state,
            "Trưởng bộ môn Cơ điện tử là ai?",
            "Họ tên: Tiến sĩ Lê Ngọc Trân - Chức vụ: Trưởng Bộ môn",
        )
        self.assertIsNotNone(state.active_person)

        for query in (
            "phòng anh ấy ở đâu",
            "email của thầy ấy là gì",
            "chuyên môn của vị đó là gì",
        ):
            result = ContextResolver().resolve(query, state)
            self.assertTrue(result.is_follow_up, msg=query)
            self.assertFalse(result.needs_clarification, msg=query)
            self.assertIn("Lê Ngọc Trân", result.resolved_query)

    def test_legitimate_iuh_room_and_major_continuation_still_inherits(self):
        """Follow-up phòng/ngành IUH hợp lệ vẫn phải nối entity đang active."""
        manager = SessionManager()
        state = manager.start_session()
        state.active_room = {"name": "Phòng X03.06", "code": "X03.06"}
        state.active_major = {"name": "Công nghệ Kỹ thuật Cơ điện tử"}

        room_result = ContextResolver().resolve("phòng đó ở đâu", state)
        self.assertTrue(room_result.is_follow_up)
        self.assertFalse(room_result.needs_clarification)
        self.assertIn("X03.06", room_result.resolved_query)

        major_result = ContextResolver().resolve("ngành này học mấy năm", state)
        self.assertTrue(major_result.is_follow_up)
        self.assertFalse(major_result.needs_clarification)
        self.assertIn("Công nghệ Kỹ thuật Cơ điện tử", major_result.resolved_query)

    def test_independent_technical_topic_remains_independent(self):
        """Chủ đề kỹ thuật độc lập không có active entity vẫn độc lập."""
        state = SessionManager().start_session()

        for query in (
            "vision dùng camera gì",
            "khí nén chọn xi lanh nào",
            "BLDC cần ESC bao nhiêu A",
            "CAD vẽ bản vẽ 2D hay 3D",
        ):
            result = ContextResolver().resolve(query, state)
            self.assertFalse(result.is_follow_up, msg=query)
            self.assertFalse(result.needs_clarification, msg=query)
            self.assertEqual(result.resolved_query, query)

    def test_negative_staff_followup_after_servo_question(self):
        """Sau câu servo, follow-up nhân sự thật vẫn được nhận diện là follow-up."""
        manager = SessionManager()
        state = manager.start_session()
        memory = EntityMemory(self.db_path)
        memory.update_state(
            state,
            "Trưởng bộ môn Cơ điện tử là ai?",
            "Họ tên: Tiến sĩ Lê Ngọc Trân - Chức vụ: Trưởng Bộ môn",
        )
        state.active_major = {"name": "Công nghệ Kỹ thuật Cơ điện tử"}

        ContextResolver().resolve(
            "đồng bộ theo vị trí thử nghiệm nào chứng minh an toàn", state
        )
        result = ContextResolver().resolve("còn số điện thoại của thầy ấy", state)

        self.assertTrue(result.is_follow_up)
        self.assertFalse(result.needs_clarification)

    def test_continuation_phone_still_inherits_person(self):
        """'còn số điện thoại' vẫn phải nối người đang active."""
        manager = SessionManager()
        state = manager.start_session()
        memory = EntityMemory(self.db_path)
        memory.update_state(
            state,
            "Trưởng bộ môn Cơ điện tử là ai?",
            "Họ tên: Tiến sĩ Lê Ngọc Trân - Chức vụ: Trưởng Bộ môn",
        )

        result = ContextResolver().resolve("còn số điện thoại", state)

        self.assertTrue(result.is_follow_up)
        self.assertIn("Lê Ngọc Trân", result.resolved_query)

    def test_continuation_room_still_inherits_person(self):
        """'phòng anh ấy ở đâu' vẫn phải nối người đang active."""
        manager = SessionManager()
        state = manager.start_session()
        memory = EntityMemory(self.db_path)
        memory.update_state(
            state,
            "Trưởng bộ môn Cơ điện tử là ai?",
            "Họ tên: Tiến sĩ Lê Ngọc Trân - Chức vụ: Trưởng Bộ môn",
        )

        result = ContextResolver().resolve("phòng anh ấy ở đâu", state)

        self.assertTrue(result.is_follow_up)
        self.assertIn("Lê Ngọc Trân", result.resolved_query)

    def test_update_state_does_not_pollute_last_topic_with_category_code(self):
        """state.last_topic không bị ghi đè bằng 'kien_thuc'/'phong_ban'."""
        state = SessionManager().start_session()
        memory = EntityMemory(self.db_path)
        state.last_topic = "PLC"
        memory.update_state(state, "Nó hoạt động như thế nào?", "")
        self.assertEqual(state.last_intent, "knowledge_lookup")
        self.assertEqual(state.last_intent_group, "kien_thuc")
        # Chủ đề kỹ thuật thực tế ("PLC") được giữ nguyên khi câu hỏi chỉ dùng đại từ
        self.assertEqual(state.last_topic, "PLC")
        res = ContextResolver().resolve("Ứng dụng của nó là gì?", state)
        self.assertTrue(res.is_follow_up)
        self.assertIn("PLC", res.resolved_query)
        self.assertNotIn("kien_thuc", res.resolved_query)

    def test_verified_answer_populates_unambiguous_entity_when_query_omits_name(self):
        """Khi câu hỏi hỏi theo chức vụ, thực thể trong câu trả lời sqlite_tool được lưu vào phiên."""
        state = SessionManager().start_session()
        memory = EntityMemory(self.db_path)
        # Câu trả lời từ LLM local/deepseek không được phép ghi vào bộ nhớ thực thể
        memory.update_state_from_verified_answer(
            state,
            "Ai phụ trách bộ môn?",
            "Dạ Tiến sĩ Lê Ngọc Trân phụ trách tại phòng X03.06 ạ.",
            provider="local",
        )
        self.assertIsNone(state.active_person)

        # Câu trả lời từ sqlite_tool khớp đúng 1 giảng viên & 1 phòng được ghi nhận
        memory.update_state_from_verified_answer(
            state,
            "Ai phụ trách bộ môn?",
            "Dạ Tiến sĩ Lê Ngọc Trân là Trưởng Bộ môn Cơ điện tử, làm việc tại phòng X03.06 ạ.",
            provider="sqlite_tool",
        )
        self.assertIsNotNone(state.active_person)
        self.assertEqual(state.active_person["name"], "Lê Ngọc Trân")
        self.assertIsNotNone(state.active_room)
        self.assertEqual(state.active_room["code"], "X03.06")

        # Lượt tiếp theo hỏi bằng đại từ hoặc hỏi về "phòng đó" đều giải tham chiếu chính xác
        person_followup = ContextResolver().resolve("Cho xin email của thầy ấy", state)
        self.assertTrue(person_followup.is_follow_up)
        self.assertIn("Lê Ngọc Trân", person_followup.resolved_query)

        room_followup = ContextResolver().resolve("Phòng đó có thiết bị gì?", state)
        self.assertTrue(room_followup.is_follow_up)
        self.assertIn("X03.06", room_followup.resolved_query)

    def test_cnc_co_do_chinh_xac_and_thay_hoc_do_not_hijack_active_person(self):
        """Regression P1: 'Máy CNC có độ chính xác bao nhiêu?' và 'Thầy Học dạy môn gì?'
        không bị nhận nhầm là đại từ 'cô đó' hay gắn sang active_person cũ."""
        state = SessionManager().start_session()
        state.active_person = {
            "id": 37,
            "name": "Lê Ngọc Trân",
            "degree": "TS",
            "role": "Trưởng Bộ môn",
            "department": "Bộ môn Cơ điện tử",
        }
        res_cnc = ContextResolver().resolve("Máy CNC có độ chính xác bao nhiêu?", state)
        self.assertFalse(res_cnc.is_follow_up)
        self.assertEqual(res_cnc.resolved_query, "Máy CNC có độ chính xác bao nhiêu?")
        self.assertNotIn("Lê Ngọc Trân", res_cnc.resolved_query)

        res_hoc = ContextResolver().resolve("Thầy Học dạy môn gì?", state)
        self.assertFalse(res_hoc.is_follow_up)
        self.assertEqual(res_hoc.resolved_query, "Thầy Học dạy môn gì?")
        self.assertNotIn("Lê Ngọc Trân", res_hoc.resolved_query)

        res_hoc_no_accent = ContextResolver().resolve("thay hoc day mon gi", state)
        self.assertFalse(res_hoc_no_accent.is_follow_up)
        self.assertEqual(res_hoc_no_accent.resolved_query, "thay hoc day mon gi")
        self.assertNotIn("Lê Ngọc Trân", res_hoc_no_accent.resolved_query)

        state.active_room = {
            "id": 8,
            "code": "X03.06",
            "name": "Phòng Trưởng bộ môn Cơ điện tử",
        }
        for independent_room_query in (
            "Phòng đo lường có thiết bị gì?",
            "Phòng đồ án có thiết bị gì?",
            "Phòng đồ họa có máy gì?",
            "phong do an co may gi",
        ):
            res_indep = ContextResolver().resolve(independent_room_query, state)
            self.assertFalse(res_indep.is_follow_up, msg=independent_room_query)
            self.assertEqual(res_indep.resolved_query, independent_room_query)
            self.assertNotIn("X03.06", res_indep.resolved_query)

        res_unaccented_room = ContextResolver().resolve("phong do co thiet bi gi", state)
        self.assertTrue(res_unaccented_room.is_follow_up)
        self.assertIn("X03.06", res_unaccented_room.resolved_query)

        res_email_dot = ContextResolver().resolve("Cho xin email của thầy ấy.", state)
        self.assertTrue(res_email_dot.is_follow_up)
        self.assertIn("Lê Ngọc Trân", res_email_dot.resolved_query)


if __name__ == "__main__":
    unittest.main()
