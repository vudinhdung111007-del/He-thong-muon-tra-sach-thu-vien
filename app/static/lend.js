// Trang Cho mượn (WF-1). Trang chỉ hỏi và hiện; được mượn hay không là do Loan Service quyết định.

import {
  $, api, dateText, element, inTurn, inTypeOrder, lowerFirst, note, rowButton, showMenu, typed, typeName,
} from "./common.js";

let reader = null; // bạn đọc đã kiểm tra thẻ xong; null thì chưa thêm hay ghi được gì
let basket = []; // các tài liệu được nhận, theo thứ tự thêm
let request = null; // phiếu yêu cầu bạn đọc đến nhận; null là mượn thẳng tại quầy

// ---- UC-01: kiểm tra thẻ ----
async function checkReader(code) {
  note($("result"), "", []);
  await loadReader(code);
  if (reader) $("copy-no").focus();
}

async function loadReader(code) {
  if (reader?.user_code !== code) {
    basket = []; // đổi người thì bỏ danh sách và phiếu của người trước
    follow(null);
  }
  reader = null;
  $("reader-summary").textContent = "";
  $("desk").hidden = true;
  note($("reader-message"), "", []);
  note($("copy-message"), "", []);

  const found = await api("GET", `/readers/${encodeURIComponent(code)}`);
  const who = `${found.full_name}, ${lowerFirst(found.group_name)}, ${found.unit}.`;
  if (found.card_problem) {
    note($("reader-message"), "warning", [who, found.card_problem.message]);
    return;
  }
  reader = found;
  $("reader-code").value = found.user_code;
  $("reader-summary").textContent = `${who} Thẻ hợp lệ đến ${dateText(found.card_expires_on)}.`;
  $("held").textContent = found.loans.length
    ? `Đang giữ: ${found.loans.map((loan) => `${loan.accession_no} (${dueText(loan.due_on)})`).join(", ")}`
    : "Chưa giữ tài liệu nào.";
  $("desk").hidden = false;
  render();
}

const dueText = (due) => (due ? `hạn ${dateText(due)}` : "không giới hạn");

// Mã trong ô khác người đã kiểm tra thì giấu phần dưới, để không ghi nhầm cho người trước.
function hideDeskIfReaderChanged() {
  $("desk").hidden = typed($("reader-code")) !== reader?.user_code;
}

// ---- UC-04 bước 5: trang Vào kho tìm tài liệu đưa sang đây kèm số phiếu, /lend?request=3 ----
async function collect(number) {
  const found = await api("GET", `/requests/${encodeURIComponent(number)}`);
  if (found.status !== "ready") {
    throw new Error(`Phiếu ${found.request_id} không ở trạng thái sẵn sàng nhận. Xem lại ở trang Vào kho tìm tài liệu.`);
  }
  await loadReader(found.reader_code);
  if (!reader) return; // thẻ không mượn được, lý do đã hiện
  follow(found);
  await addCopies(picked());
  $("reader-code").select(); // chờ quét thẻ: đúng người thì danh sách còn nguyên
}

// Số phiếu nằm luôn trong địa chỉ trang, nên tải lại trang hay đăng nhập lại vẫn là phiếu này.
function follow(found) {
  request = found;
  history.replaceState(null, "", request ? `/lend?request=${request.request_id}` : "/lend");
}

const picked = () => request.items.filter((item) => item.result === "picked").map((item) => item.accession_no);

// ---- UC-05 bước 2 đến 4: thêm từng tài liệu ----
async function addCopies(numbers) {
  if (!reader) return;
  const before = basket.map((item) => item.accession_no);
  const query = new URLSearchParams([["reader", reader.user_code], ...[...before, ...numbers].map((no) => ["copy", no])]);
  const { items } = await api("GET", `/loans/preview?${query}`);

  // Hạn trả CBTV đã nhập tay cho các dòng cũ thì giữ lại.
  basket = items.flatMap((item, i) => (item.problem ? [] : [{ ...item, ...typedDue(basket[i]) }]));
  note(
    $("copy-message"),
    "warning",
    items.flatMap((item, i) =>
      item.problem
        ? [`${item.accession_no} ${i < before.length ? "phải bỏ ra" : "chưa thêm được"}: ${lowerFirst(item.problem.message)}`]
        : [],
    ),
  );
  render();
}

const typedDue = (item) => (item?.due_by_hand ? { due_on: item.due_on, unlimited: item.unlimited } : {});

function remove(item) {
  basket = basket.filter((other) => other !== item);
  note($("copy-message"), "", []);
  render();
  $("copy-no").focus();
}

// ---- UC-05 bước 5, 6: ghi mượn ----
async function lend() {
  if (!reader || !basket.length) return;
  $("lend").disabled = true;
  try {
    await finish(await send());
  } finally {
    $("lend").disabled = false;
  }
}

// Trả về hai danh sách: bản đã ghi, bản bị từ chối. Trả về null khi phải sửa rồi gửi lại.
async function send() {
  try {
    return await api("POST", "/loans", {
      reader_code: reader.user_code,
      request_id: request?.request_id ?? null,
      items: basket.map((item) => ({ accession_no: item.accession_no, ...typedDue(item) })),
    });
  } catch (error) {
    if (error.code === "NOTHING_LENT") {
      const reasons = Object.entries(error.fields);
      return { lent: [], rejected: reasons.map(([accession_no, message]) => ({ accession_no, message })) };
    }
    basket.forEach((item) => (item.wrong = error.fields[item.accession_no]));
    render();
    note($("copy-message"), "warning", [error.message]);
    $("basket").querySelector("[aria-invalid]")?.focus();
    return null;
  }
}

// Ghi xong: danh sách trống, số cuốn đang giữ đọc lại từ máy chủ, con trỏ về ô mã để đón người kế tiếp.
async function finish(answer) {
  if (!answer) return;
  const { lent, rejected } = answer;
  basket = [];
  if (lent.length) {
    note($("result"), "success", [
      `Đã ghi mượn ${lent.length} tài liệu cho ${reader.full_name}. Báo hạn trả cho bạn đọc:`,
      ...lent.map((loan) => `${loan.accession_no}: ${dueText(loan.due_on)}`),
      ...(request ? [closedText(lent)] : []),
    ]);
    follow(null);
  }
  await loadReader(reader.user_code);
  note(
    $("copy-message"),
    "warning",
    rejected.map((copy) => `${copy.accession_no} không ghi được: ${lowerFirst(copy.message)}`),
  );
  $("reader-code").focus();
  $("reader-code").select();
}

// Ghi mượn xong thì phiếu đóng, bản nào bạn đọc không lấy thì hết giữ chỗ.
function closedText(lent) {
  const left = picked().filter((number) => !lent.some((loan) => loan.accession_no === number));
  return `Phiếu ${request.request_id} đã đóng.${left.length ? ` Cất ${left.join(", ")} về kho.` : ""}`;
}

// ---- Vẽ lại phần danh sách ----
function render() {
  $("by-request").textContent = request
    ? `Ghi mượn theo phiếu ${request.request_id}. Cuốn nào bạn đọc không lấy thì bấm Bỏ, ghi mượn xong phiếu sẽ đóng.`
    : "";
  $("counts").replaceChildren("Tính cả cuốn đang thêm:", ...counts().map(countBar));
  $("basket").tBodies[0].replaceChildren(...basket.map(row));
  $("basket").hidden = $("confirm").hidden = basket.length === 0;
  const limit = reader.max_per_loan ? `, mỗi lần tối đa ${String(reader.max_per_loan).padStart(2, "0")}` : "";
  $("reminder").textContent = `${basket.length} tài liệu${limit}. Báo hạn trả cho bạn đọc trước khi giao tài liệu.`;
  $("lend").textContent = `Ghi mượn ${basket.length} tài liệu`;
}

function counts() {
  const bars = inTypeOrder(reader.counts).map((count) => ({
    name: typeName(count),
    held: count.held + basket.filter((item) => item.type_code === count.type_code).length,
    max: count.max_copies,
  }));
  if (reader.max_total) {
    bars.push({ name: "Tính chung", held: reader.loans.length + basket.length, max: reader.max_total });
  }
  return bars;
}

function countBar({ name, held, max }) {
  const bar = element("progress", { max, value: held });
  bar.setAttribute("aria-label", `${name}: ${held} trên ${max}`);
  return element("span", { className: "count" }, name, bar, `${held} / ${max}`);
}

function row(item) {
  return element(
    "tr",
    {},
    element("td", {}, item.accession_no),
    element("td", {}, item.title),
    element("td", {}, typeName(item)),
    element("td", {}, ...(item.due_by_hand ? dueInputs(item) : [dateText(item.due_on)])),
    element("td", {}, rowButton("Bỏ", item.accession_no, () => remove(item))),
  );
}

// Nhánh 4b: quy định không nêu số ngày thì CBTV nhập hạn trả, hoặc chọn không giới hạn.
function dueInputs(item) {
  const shown = element("span", { className: "hint" });
  const day = element("input", { type: "date", max: "9999-12-31", value: item.due_on ?? "", disabled: Boolean(item.unlimited) });
  const forever = element("input", { type: "checkbox", checked: Boolean(item.unlimited) });
  // Trình duyệt tiếng Anh hiện tháng trước ngày, nên viết lại ngày đã chọn cho khỏi nhầm.
  const update = () => {
    item.due_on = day.value || null;
    item.unlimited = forever.checked;
    day.disabled = forever.checked;
    shown.textContent = item.due_on && !item.unlimited ? `ngày ${dateText(item.due_on)}` : "";
  };
  day.addEventListener("input", update);
  forever.addEventListener("change", update);
  day.setAttribute("aria-label", `Hạn trả của ${item.accession_no}`);
  update();
  const cells = [day, shown, element("label", {}, forever, "Không giới hạn (giáo trình thuộc bộ môn giảng dạy)")];
  if (item.wrong) {
    day.setAttribute("aria-invalid", "true");
    cells.push(element("p", { className: "wrong" }, item.wrong));
  }
  return cells;
}

// ---- Nối nút bấm với các việc ở trên ----
const showError = (error) => note($("reader-message"), "warning", [error.message]);

$("reader-code").addEventListener("input", hideDeskIfReaderChanged);

$("find-reader").addEventListener("submit", (event) => {
  event.preventDefault();
  const code = typed($("reader-code"));
  if (code) inTurn(() => checkReader(code), showError);
});

$("add-copy").addEventListener("submit", (event) => {
  event.preventDefault();
  const number = typed($("copy-no"));
  $("copy-no").value = ""; // trống ngay để quét được cuốn kế tiếp
  if (number) inTurn(() => addCopies([number]), (error) => note($("copy-message"), "warning", [error.message]));
});

$("lend").addEventListener("click", () => {
  inTurn(lend, showError);
});

showMenu();
const asked = new URLSearchParams(location.search).get("request");
if (asked) inTurn(() => collect(asked), showError);
