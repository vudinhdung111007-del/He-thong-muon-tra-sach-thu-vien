// Trang Vào kho tìm tài liệu (WF-4, nửa bên phải): lấy sách theo phiếu, giữ chỗ, hủy phiếu (UC-04).

import { $, RESULTS, api, element, inTurn, note, rowButton, showMenu, timeText } from "./common.js";

let openedId = null; // số của phiếu đang mở để lấy sách

const showError = (error) => note($("message"), "warning", [error.message]);

// ---- Bước 1, 2: phiếu gửi trước đứng trước, mỗi lúc mở một phiếu ----
// Vào trang thì mở sẵn phiếu đầu. Xong một phiếu thì không tự mở phiếu kế: nút "Đã lấy" của phiếu kế sẽ hiện ra
// đúng chỗ con trỏ chuột đang đứng, bấm thừa một cái là ghi nhầm, mà kết quả đã ghi thì không sửa được.
async function load(openTheFirst = false) {
  const requests = await api("GET", "/requests");
  const waiting = requests.filter((request) => request.status === "processing");
  const ready = requests.filter((request) => request.status === "ready");
  if (openTheFirst) openedId = waiting[0]?.request_id;
  const opened = waiting.find((request) => request.request_id === openedId);
  const items = opened ? (await api("GET", `/requests/${openedId}`)).items : [];

  $("waiting-title").textContent = `Đang chờ lấy: ${countText(waiting)}`;
  $("ready-title").textContent = `Sẵn sàng nhận: ${countText(ready)}`;
  $("waiting").lastElementChild.replaceChildren(
    ...waiting.map((request) => (request === opened ? openedRequest(request, items) : closedRequest(request))),
  );
  $("ready").lastElementChild.replaceChildren(...ready.map(readyRequest));
}

const countText = (requests) => (requests.length ? `${requests.length} phiếu` : "không có phiếu nào");

const waitingName = ({ request_id, reader_name, requested_at }) =>
  `Phiếu ${request_id}, ${reader_name}, gửi ${timeText(requested_at)}`;

function closedRequest(request) {
  const open = () => inTurn(() => openAnother(request.request_id), showError);
  return element(
    "div",
    { className: "request row ends" },
    element("h3", {}, waitingName(request)),
    rowButton("Mở", `phiếu ${request.request_id}`, open),
  );
}

async function openAnother(id) {
  openedId = id;
  note($("message"), "", []);
  await loadAndKeepPlace();
}

function openedRequest(request, items) {
  const headings = ["Số ĐKCB", "Nhan đề", "DDC, Cutter", "Kết quả"].map((name) => element("th", {}, name));
  return element(
    "div",
    { className: "request" },
    element("h3", { id: "opened", tabIndex: -1 }, waitingName(request)),
    element(
      "table",
      {},
      element("thead", {}, element("tr", {}, ...headings)),
      element("tbody", {}, ...items.map((item) => itemRow(request, item))),
    ),
  );
}

function itemRow(request, item) {
  const button = (name, result) =>
    rowButton(name, item.accession_no, () => inTurn(() => record(request, item, result), showError));
  const result =
    item.result === "searching"
      ? element("div", { className: "actions" }, button("Đã lấy", "picked"), button("Không tìm thấy", "not_found"))
      : RESULTS[item.result];
  return element(
    "tr",
    {},
    element("td", {}, item.accession_no),
    element("td", {}, item.title),
    element("td", {}, `${item.ddc}, ${item.cutter}`),
    element("td", {}, result),
  );
}

// ---- Bước 3, 4: ghi kết quả từng tài liệu ----
async function record({ request_id }, { accession_no }, result) {
  note($("message"), "", []);
  try {
    const after = await api("PUT", `/requests/${request_id}/items/${accession_no}`, { result });
    const picked = after.items.filter((item) => item.result === "picked").length;
    if (after.status === "ready") {
      note($("message"), "success", [
        `Phiếu ${request_id} đã sẵn sàng nhận, ${picked} bản đang giữ chỗ cho ${after.reader_name}. ` +
          "Cất ở quầy chờ bạn đọc đến.",
      ]);
    } else if (after.status === "closed") {
      note($("message"), "warning", [`Phiếu ${request_id} đã đóng vì không lấy được bản nào.`]);
    }
  } finally {
    await loadAndKeepPlace(); // kể cả khi bị từ chối, vì quầy khác có thể đã ghi trước
  }
}

// Con trỏ bàn phím về tên phiếu, không về nút: máy quét tự nhấn Enter, đứng ở nút là bấm hộ nút đó.
async function loadAndKeepPlace() {
  await load();
  ($("opened") ?? $("waiting-title")).focus();
}

// ---- Bước 5, nhánh 5a: bạn đọc đến nhận, hoặc không đến ----
function readyRequest(request) {
  const { request_id, reader_name, picked } = request;
  const lend = element("a", { className: "button main", href: `/lend?request=${request_id}` }, "Ghi mượn");
  lend.setAttribute("aria-label", `Ghi mượn phiếu ${request_id}`);
  const cancelButton = rowButton("Hủy phiếu", request_id, () => inTurn(() => cancel(request), showError));
  return element(
    "div",
    { className: "request row ends" },
    element("h3", {}, `Phiếu ${request_id}, ${reader_name}, ${picked} bản đang giữ chỗ`),
    element("div", { className: "actions" }, lend, cancelButton),
  );
}

async function cancel({ request_id, reader_name, picked }) {
  const sure = await ask(`Hủy phiếu ${request_id} của ${reader_name}? ${picked} bản đang giữ chỗ sẽ trở lại sẵn sàng.`);
  if (!sure) return;
  note($("message"), "", []);
  try {
    const after = await api("PUT", `/requests/${request_id}/cancel`);
    const copies = after.items.filter((item) => item.result === "picked").map((item) => item.accession_no);
    note($("message"), "success", [`Đã hủy phiếu ${request_id} của ${reader_name}. Cất ${copies.join(", ")} về kho.`]);
  } finally {
    await load();
  }
}

// Hỏi lại một lần. Phím Enter và phím Esc đều là giữ lại phiếu.
function ask(question) {
  const box = $("ask");
  $("question").textContent = question;
  box.returnValue = "";
  box.showModal();
  return new Promise((answer) => {
    box.addEventListener("close", () => answer(box.returnValue === "yes"), { once: true });
  });
}

showMenu();
inTurn(() => load(true), showError);
