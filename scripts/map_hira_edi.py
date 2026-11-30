"""[폐기됨 2026-11-30] 이 스크립트는 더 이상 쓰지 않는다.
이유: (1) '주성분코드'를 포함한 첫 열(= 주성분코드_동일제형)을 읽었고, (2) 급여목록 판을 파일 수정시각으로 골랐다.
     이 때문에 EDI 2,841건에 잘못된 값이 들어갔다(2026-11-27 확인, 이전 값은 ingredient_code_prev 에 보관).
대체: scripts/load_benefit_lists.py  (파일명 기준일로 판 선택, '주성분코드' 열만 사용, 드라이런 기본, 이력 보관)
"""
import sys
sys.exit("map_hira_edi.py 는 폐기되었습니다. scripts/load_benefit_lists.py 를 사용하세요 (기본 드라이런, --apply 로 기록).")
