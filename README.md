# 편의점 발주·재고·판매 관리 시스템

2026-2 데이터베이스 설계 5조 프로젝트입니다. 카테고리·상품·공급업체 관리, 발주·입고, LOT 재고, 바코드 판매와 통계를 제공하는 로컬 Flask 웹앱입니다.

## 먼저 확인할 내용

- 이 안내의 새 설치 절차는 **테스트용 빈 데이터베이스**를 대상으로 합니다.
- 운영 또는 기존 `team5_db`를 시험용으로 사용하지 마세요. 테스트 데이터가 업무 데이터와 섞일 수 있습니다.
- `sql/01_schema.sql`에는 `DROP DATABASE IF EXISTS team5_db`가 들어 있습니다. 기존 파일을 실행하면 `team5_db` 전체가 삭제됩니다. 아래 안내에서는 이 파일을 실행하지 않습니다.
- `.env`에는 MySQL 비밀번호가 들어가므로 공유하거나 Git에 올리지 마세요.

## 필요한 프로그램

- Windows 10/11
- Python 3.10 이상
- MySQL Server 8.0 이상 (이 프로젝트는 MySQL 8.0.46에서 확인했습니다.)
- MySQL Workbench (데이터베이스와 테이블을 확인할 때 사용)

MySQL Server가 실행 중이어야 합니다. Workbench는 선택 사항이지만 초보자에게 권장합니다.

## 1. 프로젝트 폴더 준비

프로젝트를 ZIP으로 받았다면 압축을 푼 뒤 파일 탐색기에서 프로젝트 폴더를 여세요. 주소 표시줄에 `cmd`를 입력하고 Enter를 누르면 해당 폴더 위치에서 명령 프롬프트가 열립니다. Git으로 받는 경우에는 Git이 설치된 CMD에서 다음처럼 실행합니다.

```cmd
git clone https://github.com/jin3017/db-design-team5.git
cd db-design-team5
```

프로젝트 경로는 `C:\dev\db-design-team5`처럼 짧은 위치를 권장합니다.

## 2. Python 환경 설치

프로젝트 폴더에서 다음 명령을 차례대로 실행합니다.

```cmd
py -3 --version
py -3 -m venv .venv
.venv\Scripts\activate
python -m pip install --upgrade pip
pip install -r requirements.txt
```

`py -3 --version`에서 Python 3.10 이상이 표시되어야 합니다. 가상환경을 켜면 명령 프롬프트 앞에 `(.venv)`가 표시됩니다.

## 3. MySQL 테스트 데이터베이스 만들기

MySQL Workbench에서 로컬 MySQL 연결을 열고 새 SQL 탭에서 아래를 실행합니다. `team5_db_test`가 이미 있다면 새 이름을 정해 아래 안내의 이름을 모두 같은 값으로 바꾸세요. Workbench 왼쪽 `SCHEMAS` 목록에서 만든 DB를 더블클릭해 기본 스키마로 선택합니다.

```sql
CREATE DATABASE team5_db_test
  DEFAULT CHARACTER SET utf8mb4
  DEFAULT COLLATE utf8mb4_0900_ai_ci;

USE team5_db_test;
SELECT DATABASE();
```

마지막 조회 결과가 `team5_db_test`인지 확인하세요. 이어서 **같은 데이터베이스가 선택된 연결**에서 아래 파일을 차례대로 실행합니다.

1. `sql/01_schema_tables_only.sql` — 테이블 17개를 만듭니다.
2. `sql/03_triggers_selected_schema.sql` — 재고 이력 보호 및 발주 공급업체 연결 트리거 4개를 설치합니다.

Workbench에서 각 파일을 열고 번개 모양 실행 버튼을 누르세요. 파일 실행 전에 SQL 탭에서 `SELECT DATABASE();`를 실행해 `team5_db_test`가 선택되었는지 다시 확인하세요. 실행 후 다음으로 테이블·트리거 수를 확인할 수 있습니다.

```sql
SHOW TABLES;
SHOW TRIGGERS;
```

`sql/02_seed.sql`은 현재 예시 데이터가 없는 자리표시자 파일입니다. 아래 웹 화면에서 직접 데이터를 입력하세요.

> 기존 `sql/03_views.sql`과 `sql/verify_stock_integrity.sql`은 `team5_db`를 직접 선택하는 구버전 파일입니다. 새 테스트 DB에서는 위의 `*_selected_schema.sql` / `*_selected_db.sql` 파일을 사용하세요.

## 4. 웹앱의 DB 접속 설정

CMD에서 프로젝트 폴더에 있는 `.env.example`을 `.env`로 복사합니다.

```cmd
copy .env.example .env
notepad .env
```

`.env`를 열어 MySQL 접속 정보를 입력하고, `DB_NAME`을 방금 만든 테스트 DB 이름으로 설정하세요.

```dotenv
DB_HOST=127.0.0.1
DB_PORT=3306
DB_USER=root
DB_PASSWORD=여기에_본인의_MySQL_비밀번호
DB_NAME=team5_db_test
```

`.env`는 개인 컴퓨터에만 둡니다. 비밀번호를 README나 SQL 파일에 적지 마세요.

## 5. 웹앱 실행과 첫 로그인

가상환경을 활성화한 CMD에서 실행합니다.

```cmd
.venv\Scripts\activate
python run.py
```

CMD에 `Running on http://127.0.0.1:5000`이 표시되면 브라우저에서 [http://127.0.0.1:5000/](http://127.0.0.1:5000/)을 여세요. 새 데이터베이스에는 계정이 없으므로 `/setup`에서 점주 계정을 만들고 로그인합니다. 계정을 만든 뒤에는 다시 `/setup`에서 계정을 추가할 수 없고, 로그인 화면으로 이동합니다.

서버를 끌 때는 실행 중인 CMD에서 `Ctrl+C`를 누릅니다. `Address already in use` 오류가 나오면 이미 실행 중인 서버를 먼저 종료하세요.

## 현재 개발 PC의 미리 준비된 테스트 DB

이 개발 PC에는 아래 이름의 격리된 DB와 예시 데이터가 이미 준비되어 있습니다.

```text
team5_db_test_codex_20261202_dbbc7d
```

이 PC에서 그 DB를 사용할 때는 프로젝트 폴더의 `run_test_db.bat`을 실행합니다. 이 파일은 실행 중인 Flask 프로세스에만 테스트 DB 이름을 지정하며 `.env`는 수정하지 않습니다. 이 DB는 다른 컴퓨터로 프로젝트를 복사해도 자동으로 복사되지 않습니다. 새 컴퓨터에서는 위의 테스트 DB 생성 절차를 따르고 `.env`의 `DB_NAME`을 설정한 뒤 `python run.py`로 실행하세요.

테스트 DB에는 `codex_test_owner` 계정이 있습니다. 비밀번호는 README에 저장하지 말고 프로젝트 담당자에게 확인하세요. 직접 새 테스트 DB를 만든 경우에는 `/setup`에서 본인의 테스트 점주 계정을 만드세요.

## 6. 추천 시연 순서

점주 계정으로 아래 순서대로 입력하면 발주부터 판매까지 이어서 확인할 수 있습니다.

1. **카테고리** 탭에서 카테고리를 등록합니다.
2. **공급업체** 탭에서 거래처를 등록합니다.
3. **상품** 탭에서 상품명, 바코드, 카테고리, 가격, 안전재고, 소비기한 관리 여부를 입력합니다.
4. 공급업체 화면에서 방금 등록한 상품의 공급 단가를 연결합니다.
5. **발주·입고**에서 해당 공급업체와 연결된 상품으로 발주서를 작성하고 승인합니다.
6. 입고 검수에서 수량과 소비기한을 입력합니다. 정상 입고 수량만큼 `STOCK_LOT`과 `STOCK_MOVEMENT`에 기록됩니다.
7. **판매 등록** 화면에서 상품 바코드를 입력하고 Enter를 누릅니다. 같은 바코드를 두 번 스캔하면 수량이 2개가 됩니다.
8. 판매 완료 후 `SALE`, `SALE_DETAIL`, `STOCK_MOVEMENT`와 LOT 잔량을 확인합니다.

예를 들어 유효한 소비기한으로 10개를 입고하고 2개를 판매하면 LOT 잔량은 8개가 되어야 합니다. 해당 LOT의 원장은 `IN +10`, `SALE -2`이고, `remain_qty`와 원장 변화량 합계가 모두 8이어야 합니다. 판매 완료는 DB에 저장되므로 테스트 DB에서만 연습하세요.

## 7. MySQL에서 결과 확인

Workbench에서 확인할 테스트 DB를 선택한 뒤 `sql/verify_stock_integrity_selected_db.sql`을 실행합니다. 이 파일은 조회만 수행합니다. 모든 `violation_count`가 `0`이어야 합니다.

LOT 재고와 원장 수량은 다음 조회로 비교할 수 있습니다.

```sql
SELECT p.product_name, p.barcode, l.lot_id,
       l.received_qty, l.remain_qty,
       COALESCE(SUM(m.qty_change), 0) AS movement_balance
FROM PRODUCT p
JOIN STOCK_LOT l ON l.product_id = p.product_id
LEFT JOIN STOCK_MOVEMENT m ON m.lot_id = l.lot_id
GROUP BY p.product_name, p.barcode, l.lot_id, l.received_qty, l.remain_qty
ORDER BY p.product_name, l.lot_id;
```

각 LOT에서 `remain_qty`와 `movement_balance`가 같아야 합니다.

## 주요 기능과 권한

- 카테고리, 상품·바코드, 공급업체, 공급상품 단가 관리
- 발주 작성·승인·취소와 발주 입고 검수
- LOT별 재고, 소비기한 경과·임박 조회, 재고 조정·폐기
- 바코드 판매, 판매 완료 시 소비기한이 빠른 LOT부터 차감(FEFO)
- 재고 변동 원장, 매출·상품 통계, 공급업체 반품 관리
- 점주 전용 상품·거래처·발주관리·통계·재고이력 메뉴는 서버에서도 직원 접근을 제한합니다.

## 문제 해결

| 증상 | 확인할 내용 |
|---|---|
| `Can't connect to MySQL server` | MySQL Server 서비스가 실행 중인지, `DB_HOST`와 `DB_PORT`가 맞는지 확인합니다. |
| `Access denied` | `.env`의 `DB_USER`와 `DB_PASSWORD`를 확인합니다. |
| `Unknown database` | `.env`의 `DB_NAME`과 Workbench에서 만든 데이터베이스 이름이 같은지 확인합니다. |
| `No module named flask` | 가상환경을 활성화하고 `pip install -r requirements.txt`를 다시 실행합니다. |
| `Address already in use` | 이전 Flask 실행 창에서 `Ctrl+C`를 누른 뒤 다시 시작합니다. |
| 로그인 실패 | 새 DB라면 `/setup`에서 계정을 만들었는지 확인합니다. 미리 데이터가 있는 테스트 DB는 테스트 전용 계정을 사용합니다. |
| 테이블 이미 존재 오류 | 해당 DB가 비어 있는지 확인합니다. 기존 데이터를 지우기 위해 `sql/01_schema.sql`을 실행하지 마세요. |

## 폴더 구조

```text
app/
  routes/       화면 URL과 요청 처리
  services/     발주·입고·판매·재고 업무 규칙과 트랜잭션
  repositories/ MySQL 조회와 트랜잭션 연결
  templates/    HTML 화면
  static/       CSS 등 정적 파일
  db.py         .env 기반 MySQL 연결
sql/            스키마, 트리거, 검증 쿼리
docs/           요구사항·개념·스키마 문서와 재고 정합성 검증서
run.py          일반 웹앱 실행
run_test_db.bat 현재 개발 PC의 격리된 테스트 DB로 실행
.env.example    DB 접속 설정 예시
```

## 개발 유의사항

- `.env`와 MySQL 비밀번호는 공유하거나 커밋하지 않습니다.
- 기존 `team5_db`에서 `sql/01_schema.sql`을 실행하지 않습니다. 이 파일은 DB를 삭제 후 다시 만듭니다.
- 새 테스트 DB 설정에는 `sql/01_schema_tables_only.sql`과 `sql/03_triggers_selected_schema.sql`을 사용합니다.
- SQL 값은 Python에서 파라미터 바인딩(`%s`)으로 전달합니다.
- 재고 흐름을 변경한 뒤에는 선택한 테스트 DB에서 `sql/verify_stock_integrity_selected_db.sql`의 검사가 모두 0인지 확인합니다.
