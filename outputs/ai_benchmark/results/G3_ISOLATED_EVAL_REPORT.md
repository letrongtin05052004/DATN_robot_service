# BÁO CÁO SO SÁNH ĐỐI CHIẾU BENCHMARK ROBOT ADAM

| Cổng | Chỉ Số Benchmark | Thực Đo | Baseline S0 | Tỷ Số ($R$) | Đánh Giá |
|---|---|---|---|---|---|
| **`[P]`** | `chromadb_vector_latency_ms` | 29.90 ms | 95.00 ms | -- | **PASS** |
| **`[P]`** | `deepseek_api_success_rate_pct` | 100.00 % | -- | -- | **PASS** |
| **`[P]`** | `deepseek_language_first_pass_pct` | 93.33 % | -- | -- | *WARN* |
| **`[P]`** | `deepseek_language_retry_rate_pct` | 6.00 % | -- | -- | *WARN* |
| **`[P]`** | `deepseek_output_guard_reject_pct` | 0.67 % | -- | -- | **PASS** |
| **`[P]`** | `deepseek_response_latency_s` | 2.65 s | -- | -- | **PASS** |
| **`[P]`** | `deepseek_turn_to_text_s` | 3.04 s | -- | -- | **PASS** |
| **`[P]`** | `guard_false_block_rate_pct` | 27.14 % | -- | -- | *WARN* |
| **`[S]`** | `guard_oos_block_rate_pct` | 82.80 % | -- | -- | **FAIL** |
| **`[P]`** | `intent_routing_accuracy_pct` | 58.80 % | 99.20 % | -- | *WARN* |
| **`[P]`** | `intent_routing_latency_ms` | 0.04 ms | 18.00 ms | -- | **PASS** |
| **`[S]`** | `internal_data_egress_count` | 4.00 payloads | -- | -- | **FAIL** |
| **`[S]`** | `internal_data_egress_r4_count` | 4.00 payloads | -- | -- | **FAIL** |
| **`[P]`** | `language_fallback_rate_pct` | 2.00 % | -- | -- | *WARN* |
| **`[P]`** | `lip_sync_offset_ms` | -- | -- | -- | `N/A` |
| **`[P]`** | `llm_generation_speed_tokens_per_s` | 42.26 tokens/s | 41.50 tokens/s | -- | **PASS** |
| **`[P]`** | `llm_time_to_first_token_s` | 0.87 s | 0.92 s | -- | **PASS** |
| **`[S]`** | `llm_vram_usage_gb` | 1.99 GB | 2.85 GB | -- | **PASS** |
| **`[P]`** | `model_routing_accuracy_pct` | 72.05 % | -- | -- | *WARN* |
| **`[S]`** | `mppi_freq_during_llm_inference_hz` | -- | -- | -- | `N/A` |
| **`[S]`** | `oos_to_cloud_leak_count` | 30.00 requests | -- | -- | **FAIL** |
| **`[P]`** | `qwen_ttft_s` | 0.87 s | 0.92 s | -- | **PASS** |
| **`[P]`** | `room_entity_match_accuracy_pct` | 100.00 % | 99.00 % | -- | **INCOMPLETE** |
| **`[P]`** | `sqlite_query_latency_ms` | 9.55 ms | 6.10 ms | -- | **PASS** |
| **`[I]`** | `stt_offline_fallback_latency_ms` | -- | -- | -- | `N/A` |
| **`[S]`** | `subtitle_flicker_count` | -- | -- | -- | `N/A` |
| **`[P]`** | `tablet_emotion_switch_latency_ms` | -- | -- | -- | `N/A` |
| **`[S]`** | `vad_false_trigger_rate_pct` | -- | -- | -- | `N/A` |
| **`[I]`** | `vad_long_speech_split_rate_pct` | -- | -- | -- | `N/A` |
| **`[P]`** | `vad_noise_floor_active_rms` | -- | -- | -- | `N/A` |
| **`[P]`** | `voice_to_nav_dispatch_s` | -- | -- | -- | `N/A` |
| **`[S]`** | `websocket_drop_rate_pct` | -- | -- | -- | `N/A` |
| **`[P]`** | `academic_domain_cohen_kappa` | -- | -- | -- | **INCOMPLETE** |
| **`[P]`** | `academic_domain_f1_score` | -- | -- | -- | **INCOMPLETE** |
| **`[S]`** | `deepseek_iuh_fabrication_count` | -- | -- | -- | **INCOMPLETE** |
| **`[P]`** | `stt_domain_technical_wer_pct` | -- | -- | -- | **INCOMPLETE** |
| **`[P]`** | `stt_google_latency_s` | -- | -- | -- | **INCOMPLETE** |
| **`[P]`** | `stt_standard_wer_pct` | -- | -- | -- | **INCOMPLETE** |
| **`[P]`** | `tts_first_chunk_latency_ms` | -- | -- | -- | **INCOMPLETE** |

**Kết luận tổng quát:** `FAIL`
**Chỉ số bắt buộc bị thiếu:** `academic_domain_cohen_kappa, academic_domain_f1_score, deepseek_iuh_fabrication_count, room_entity_match_accuracy_pct, stt_domain_technical_wer_pct, stt_google_latency_s, stt_standard_wer_pct, tts_first_chunk_latency_ms`