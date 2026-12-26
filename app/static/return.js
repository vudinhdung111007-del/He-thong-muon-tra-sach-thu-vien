// Trang Trả tài liệu (WF-2): tìm bằng số ĐKCB, xem tài liệu, rồi mới xác nhận.

import { $, api, dateText, inTurn, note, showMenu, typed } from "./common.js";

let loan = null; // lượt mượn đang hiện trên trang

function show(found) {
  loan = found;
  $("loan").hidden = !loan;
  if (!loan) return;
  $("title").textContent = loan.title;
  $("reader").textContent = `${loan.reader_name} (${loan.reader_code})`;
  $("borrowed-on").textContent = dateText(loan.borrowed_on);
  $("due-on").textContent = dateText(loan.due_on);
}

async function find(number) {
  show(null);
  note($("message"), "", []);
  show(await api("GET", `/copies/${encodeURIComponent(number)}/loan`));
  $("copy-no").value = loan.accession_no;
  $("take-back").focus();
}

async function takeBack() {
  if (!loan) return;
  const { loan_id } = loan;
  show(null); // bấm đúp thì lần sau không còn gì để ghi
  const done = await api("PUT", `/loans/${loan_id}/return`);
  note($("message"), "success", [
    `Đã nhận trả ${done.accession_no} của ${done.reader_name} (${done.reader_code}), ngày ${dateText(done.returned_on)}.`,
  ]);
  $("copy-no").value = "";
  $("copy-no").focus();
}

const showError = (error) => note($("message"), "warning", [error.message]);

$("copy-no").addEventListener("input", () => show(null)); // gõ số khác thì lượt mượn cũ không còn trên trang

$("find-loan").addEventListener("submit", (event) => {
  event.preventDefault();
  const number = typed($("copy-no"));
  if (number) inTurn(() => find(number), showError);
});

$("take-back").addEventListener("click", () => inTurn(takeBack, showError));

showMenu();
