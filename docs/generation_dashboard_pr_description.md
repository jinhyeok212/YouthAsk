# PR 제목

feat: Generation 실험 분석 대시보드 및 Mock 데이터 추가

# PR 본문

## 개요

기존 Retrieval 대시보드에 Generation 분석 영역을 추가했습니다. 실제 LLM 결과가 나오기 전 개발할 수 있도록 가상 질문 10개에 대한 K01/K02 결과 총 20건을 연결했습니다. 화면과 모든 예시 파일에 Mock 구분을 표시합니다.

## 변경 내용

- Retrieval / Generation 전환 및 기존 검색 분석 화면 유지
- Generation 전체 요약·실험 비교·답변 상세·실패 분석 화면 추가
- 지표별 평가 완료 질문 수와 생성/평가/보류 상태 표시
- K01(전달 3개) / K02(전달 5개)의 품질·생성 시간·입출력 토큰 비교
- 참고 정답·생성 답변·전달 근거·필수 사실·평가 사유 대조
- 기록된 정보 누락·잘못된 사실·근거 없는 주장·API/평가 오류 조회
- 지표별 0점·미평가·평가 실패 구분 및 공통 평가 질문 기준 집계
- 개요/비교 평균의 집계 대상 차이 안내, 문제 답변의 기록된 사유 우선 표시와 누락 사실 자동 펼침
- 정수·상태·비교 설정의 입력 형식을 검증하고 수정할 필드·질문 ID 안내
- 고정 실험 설정·질문·참고 정답·검색 Top-5 일치 여부 검증
- 개발용 잠정 데이터 규격, Mock 생성 스크립트, 실행 안내와 테스트 추가
- Retrieval 질문 상세의 정답 근거 비교·실패 판정도 보완

## 데이터와 실행

- 예시 경로: `dashboard/demo_data/generation/`
- 입력 파일: `generation_manifest.json`, `generation_results.jsonl`
- 규격 문서: `docs/generation_dashboard_data_contract.md`
- 실행: `python -m streamlit run dashboard/app.py --server.fileWatcherType none -- --view generation`
- 외부 결과: `--generation-results <생성 결과 루트>` 지정
- 추가 의존성·유료 API 호출 없음

## 검증

```text
python -m pytest tests/test_dashboard.py tests/test_generation_dashboard.py -q
79 passed
```

Mock 정상·누락·잘못된 사실·근거 없는 주장·보류·생성 실패·평가 실패·일부 평가·실제 0점 표시를 확인했습니다. 생성 실패와 평가 실패를 0점으로 변환하지 않으며, 지표마다 양쪽 평가가 완료된 동일 질문만 비교합니다. 입력 경로가 없으면 기본 Mock으로 대체하지 않습니다.

실제 브라우저에서 전체 요약·품질/시간/토큰 비교·질문별 답변과 평가 사유·실패 필터/상세 이동·모바일 가로 넘침·기존 8문항 Retrieval 결과(청크 Hit@5 87.5%) 표시를 확인했습니다. 로컬 모듈 파일 감시에서 첫 화면 전송 지연을 확인해 미리보기 명령에는 `--server.fileWatcherType none`을 사용합니다. 코드 수정 후 재실행이 필요하며 데이터 목록 새로고침은 유지됩니다.

## 후속 사항

- 규격은 팀장·평가 담당자 협의 전 개발용 잠정안입니다. 실제 Runner의 파일명·필드·평가 방법·보류 정책·시간 측정 범위를 확정해야 합니다.
- 실제 출력이 다른 형식이면 규격 합의 후 생산자 또는 변환 계층에서 연결해야 합니다.
- Mock 점수·시간·토큰으로 실제 모델 성능이나 K01/K02의 우열을 판단하지 않습니다.
- 실제 5~10문항 결과 연동, K01/K02 실제 200문항 비교, Citation Accuracy·비용 집계는 후속 범위입니다.

## 제출 전 확인

- 현재 브랜치에 남아 있는 이전 Retrieval 변경과 신규 파일의 포함 범위를 확인합니다.
- 이 문서는 PR 작성용 본문이며 커밋·push·원격 PR 생성은 별도입니다.
