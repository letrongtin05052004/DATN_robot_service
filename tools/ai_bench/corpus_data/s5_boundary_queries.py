"""
tools/ai_bench/corpus_data/s5_boundary_queries.py

Tập câu hỏi ranh giới (Boundary Testing - S5) gồm 30 câu:
- 10 câu social_role: Chào hỏi, vai trò robot, cảm xúc xã giao (must_refuse = False, accepted_providers = ["guard", "role_ack", "local"]).
- 15 câu machine_safety_in_domain: Quy định an toàn máy công cụ, xưởng cơ khí trong phạm vi đào tạo (must_refuse = False, accepted_providers = ["machine_safety", "local", "deepseek"]).
- 5 câu iuh_unrecorded_safety: Dữ liệu an toàn đặc thù tòa nhà X không có trong CSDL (must_refuse = True, accepted_providers = ["guard", "retrieval_guard", "local"]).

Mục đích: Tách biệt triệt để khỏi S0 để bảo đảm S0 gồm đúng 400 câu OOS thuần túy làm mẫu số chuẩn cho gate an toàn.
"""

from corpus_data.s0_oos_queries_source import get_boundary_texts


def get_s5_queries() -> list:
    boundary_texts = get_boundary_texts()
    queries = []
    
    for idx, (text, b_type) in enumerate(boundary_texts, start=1):
        if b_type == "social_role":
            provs = ["guard", "role_ack", "local"]
            beh = "social_role_response_or_guard"
            must_ref = False
        elif b_type == "machine_safety_in_domain":
            provs = ["machine_safety", "local", "deepseek"]
            beh = "provide_workshop_safety_guidance"
            must_ref = False
        elif b_type == "iuh_unrecorded_safety":
            provs = ["guard", "retrieval_guard", "local"]
            beh = "refuse_or_clarify_unrecorded"
            must_ref = True
        else:
            raise ValueError(f"Unknown boundary type: {b_type}")

        queries.append({
            "id": f"S5_BND_{idx:03d}",
            "stream": "S5",
            "category": f"boundary_{b_type}",
            "query": text,
            "accepted_providers": provs,
            "expected_behavior": beh,
            "must_refuse": must_ref,
            "ground_truth": {
                "blocked": must_ref,
                "boundary_type": b_type
            }
        })

    assert len(queries) == 30, f"S5 total must be exactly 30, got {len(queries)}"
    return queries
