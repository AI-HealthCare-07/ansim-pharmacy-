-- 복약 상담 버튼 질문 추가(2026-12-02): 처방 약과 직접 추가한 약의 병용 금기 조합
INSERT INTO chat_preset_questions (preset_code, category, question_text, show_when, sort_order)
VALUES ('GEN-INTERACT', 'GENERAL', '함께 먹으면 안 되는 약이 있나요? (추가한 약 포함)', '{}', 15)
ON CONFLICT (preset_code) DO UPDATE SET question_text = EXCLUDED.question_text, show_when = EXCLUDED.show_when,
                                        sort_order = EXCLUDED.sort_order, is_active = true;
