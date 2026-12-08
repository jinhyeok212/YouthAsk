# 중복 실행 ID의 GPU 원본 보관

출처 커밋: `d4cbaebbb89fdf3527e43d297a982863b5a02f17`. 병합 기준 커밋: `4f404b1355f0bcc12fc0c9d1c5bd17a662baaa7f`.

두 브랜치가 같은 ID로 CPU와 GPU 실험을 각각 완료했다. 기본 experiments 경로는 먼저 공유된 CPU 결과를 유지하며, 이 경로에는 GPU 결과 6개와 해당 실행 YAML을 원본 Git blob 그대로 복사했다. 내부 실행 ID·Manifest·지표·입력·YAML은 수정하지 않았다. 보관본은 새로운 실행이 아니며, CPU 기록과 구분할 때 원래 ID와 출처 커밋 및 보관 경로를 함께 사용한다. registry.json의 Git blob·SHA256으로 확인할 수 있다.

이 YAML과 JSON의 절대 경로·출력 경로는 당시 실행 환경의 기록이다. 그대로 재실행하지 않는다. 후속 실행은 공용 브랜치의 다음 미사용 _vN 번호를 사용한다.

대시보드는 보관된 experiments/<원래 ID> 폴더를 --results에 직접 전달해 확인할 수 있다. 원래 커밋을 보존한 experiment/embedding-models 브랜치도 유지한다.
