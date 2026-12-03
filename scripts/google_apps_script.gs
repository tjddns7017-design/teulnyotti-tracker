/**
 * Google Apps Script: 매일 21시(KST) Google Drive '틀뇨띠' 폴더 CSV/시트 자동 동기화
 *
 * 사용법:
 * 1. Google Drive '틀뇨띠' 폴더에서 [새로 만들기] -> [Google 스프레드시트] 생성
 * 2. 상단 메뉴 [확장 프로그램] -> [Apps Script] 클릭 후 아래 코드 붙여넣기
 * 3. 왼쪽 [트리거(시계 아이콘)] -> [+ 트리거 추가]:
 *    - 실행할 함수: syncTeulnyottiDaily
 *    - 이벤트 소스: 시간 기반 -> 일 단위 타이머 -> 오후 9시~10시
 */

const CSV_RAW_URL =
  'https://raw.githubusercontent.com/tjddns7017-design/teulnyotti-tracker/main/data/teulnyotti_returns.csv';
const DRIVE_FOLDER_ID = '1lX5ohqlTp1gpeuXme7nNSxvz3UeHiFTC';

function syncTeulnyottiDaily() {
  const res = UrlFetchApp.fetch(CSV_RAW_URL, { muteHttpExceptions: true });
  if (res.getResponseCode() !== 200) {
    throw new Error('GitHub CSV fetch failed: ' + res.getResponseCode());
  }
  const csvText = res.getContentText('UTF-8').replace(/^\uFEFF/, '');
  const rows = Utilities.parseCsv(csvText);

  // 1. 현재 스프레드시트 갱신
  const ss = SpreadsheetApp.getActiveSpreadsheet();
  if (ss) {
    const sheet = ss.getSheets()[0];
    sheet.clearContents();
    if (rows.length > 0) {
      sheet.getRange(1, 1, rows.length, rows[0].length).setValues(rows);
      sheet.setFrozenRows(1);
    }
  }

  // 2. Google Drive '틀뇨띠' 폴더 내 CSV 파일도 최신본으로 갱신
  const folder = DriveApp.getFolderById(DRIVE_FOLDER_ID);
  const today = Utilities.formatDate(new Date(), 'Asia/Seoul', 'yyyyMMdd');
  const fileName = '틀뇨띠_수익률_조사표_' + today + '.csv';
  const existing = folder.getFilesByName(fileName);
  if (existing.hasNext()) {
    existing.next().setContent('\uFEFF' + csvText);
  } else {
    folder.createFile(fileName, '\uFEFF' + csvText, MimeType.CSV);
  }
}
