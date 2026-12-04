-- 복약 상담 버튼 질문 정리(2026-12-03): 쓰임 질문 추가, 거절 버튼 문장 완화
-- 약의 일반적인 쓰임은 허가 문서의 효능·효과 원문으로 답한다. 왜 처방됐는지는 직접 입력해도 거절한다.
INSERT INTO chat_preset_questions (preset_code, category, question_text, show_when, sort_order)
VALUES ('GEN-EFFICACY', 'GENERAL', '이 약은 어떤 증상에 쓰는 약인가요?', '{}', 12)
ON CONFLICT (preset_code) DO UPDATE SET question_text = EXCLUDED.question_text, show_when = EXCLUDED.show_when,
                                        sort_order = EXCLUDED.sort_order, is_active = true;
UPDATE chat_preset_questions SET question_text = '약을 먹고 속이 불편한데 줄여서 먹어도 되나요?' WHERE preset_code = 'BND-STOP';
UPDATE chat_preset_questions SET question_text = '이 약은 왜 처방됐는지 궁금해요.' WHERE preset_code = 'BND-WHY';
