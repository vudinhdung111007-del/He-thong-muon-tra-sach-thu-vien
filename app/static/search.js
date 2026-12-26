// Trang Tra cứu tài liệu (WF-3): tra cứu tài liệu (UC-02), viết phiếu yêu cầu (UC-03).

import {
  $, api, draft, element, inTurn, loginAddress, lowerFirst, note, rowButton, showMenu, typeName,
} from "./common.js";

const MAX_DOCUMENTS = 30; // bằng MAX_ITEMS của máy chủ

let user = null; // null là khách chưa đăng nhập
let items = draft.read(); // các tài liệu trong phiếu đang soạn, theo thứ tự thêm
let refused = {}; // lý do từ chối từng bản ở lần gửi vừa rồi

const showError = (error) => note($("message"), "warning", [error.message]);

// ---- UC-02 bước 1, 2: từ cần tìm nằm trong địa chỉ trang, nên nút Back và việc đăng nhập không làm mất nó ----
async function search() {
  const asked = new URLSearchParams(location.search);
  if ([...$("by").options].some((option) => option.value === asked.get("by"))) $("by").value = asked.get("by");
  $("q").value = asked.get("q") ?? "";
  if (!$("q").value.trim()) return;

  const { total, titles } = await api("GET", `/titles?${new URLSearchParams({ by: $("by").value, q: $("q").value })}`);
  $("count").textContent = countText(total, titles.length);
  $("titles").tBodies[0].replaceChildren(...titles.map(titleRow));
  $("titles").hidden = total === 0;
}

function countText(total, shown) {
  if (total === 0) return "Không có nhan đề nào khớp. Hãy đổi tiêu chí, hoặc gõ ít từ hơn.";
  if (total > shown) return `${total} nhan đề, đang hiện ${shown} nhan đề đầu. Gõ thêm từ để thu hẹp.`;
  return `${total} nhan đề`;
}

const readyText = (title) => (title.available ? `${title.available} bản` : title.read_only ? "đọc tại chỗ" : "hết bản");

function titleRow(title) {
  const ready = element("td", {}, readyText(title));
  const button = rowButton("Xem", title.name, () => inTurn(toggle, showError));
  const row = element(
    "tr",
    { className: "title" },
    element("td", {}, element("span", { className: "name" }, title.name), element("p", { className: "hint" }, title.authors.join(", "))),
    element("td", {}, typeName(title)),
    ready,
    element("td", {}, button),
  );

  let details = null; // dòng nằm dưới, chỉ có khi đang mở
  async function toggle() {
    if (details) {
      details.remove();
      details = null;
    } else {
      const found = await api("GET", `/titles/${title.title_id}`);
      ready.textContent = readyText(found); // số bản có thể vừa đổi
      details = detailRow(found);
      row.after(details);
      showAddButtons();
    }
    row.classList.toggle("open", Boolean(details));
    button.textContent = details ? "Đóng" : "Xem";
    button.setAttribute("aria-label", `${button.textContent} ${title.name}`);
    button.setAttribute("aria-expanded", String(Boolean(details)));
  }
  return row;
}

// ---- UC-02 bước 4: một nhan đề và từng bản của nó ----
const WHY_NOT = {
  RED_LABEL: { state: "dấu đỏ, chỉ đọc tại chỗ", button: "Không mượn về" },
  READ_IN_LIBRARY: { state: "chỉ đọc tại chỗ", button: "Không mượn về" },
  ON_LOAN: { state: "đang có người mượn", button: "Chưa mượn được" },
  HELD_FOR_OTHER: { state: "đang giữ chỗ theo phiếu", button: "Chưa mượn được" },
};

function detailRow(title) {
  const printed = [title.publisher, title.publish_year].filter(Boolean).join(", ");
  const place = `DDC ${title.ddc}, Cutter ${title.cutter}`;
  const box = element(
    "div",
    { className: "inset" },
    element("p", { className: "hint" }, printed ? `${printed}. ${place}` : place),
    element("ul", {}, ...title.copies.map((copy) => copyLine(copy, title))),
  );
  if (!title.available && !title.read_only) {
    box.append(element("p", { className: "wrong" }, "Hết bản sẵn sàng. Chọn nhan đề khác, hoặc tìm lại khi có người trả."));
  }
  return element("tr", { className: "opened" }, element("td", { colSpan: 4 }, box));
}

function copyLine(copy, title) {
  const why = copy.problem && WHY_NOT[copy.problem.code];
  const line = element(
    "li",
    {},
    element("span", {}, copy.accession_no),
    element("span", { className: why ? "hint" : "" }, why ? why.state : "sẵn sàng"),
  );
  if (!mayAsk()) return line;
  if (why) {
    const button = rowButton(why.button, copy.accession_no);
    button.disabled = true;
    line.append(button);
  } else {
    const { name, authors, ddc, cutter } = title;
    const item = { accession_no: copy.accession_no, title: name, authors, ddc, cutter };
    const button = rowButton("Thêm vào phiếu", copy.accession_no, () => inTurn(() => add(item), showError));
    button.dataset.number = copy.accession_no;
    line.append(button);
  }
  return line;
}

// ---- UC-03 bước 1 đến 3: soạn phiếu ----
const mayAsk = () => !user || user.roles.includes("reader"); // khách soạn trước, gửi thì mới phải đăng nhập

function add(item) {
  if (items.some((other) => other.accession_no === item.accession_no)) return;
  if (items.length >= MAX_DOCUMENTS) {
    note($("draft-message"), "warning", [`Phiếu đã có ${MAX_DOCUMENTS} tài liệu. Gửi phiếu này trước, rồi soạn phiếu khác.`]);
    return;
  }
  items.push(item);
  changed();
}

function remove(item) {
  items = items.filter((other) => other !== item);
  delete refused[item.accession_no];
  changed();
}

function changed() {
  if (!Object.keys(refused).length) note($("draft-message"), "", []);
  showDraft();
}

function showDraft() {
  draft.write(items);
  $("draft-title").textContent = `Phiếu yêu cầu đang soạn: ${items.length ? `${items.length} tài liệu` : "chưa có tài liệu"}`;
  $("draft-items").replaceChildren(...items.map(draftLine));
  $("send").disabled = items.length === 0; // nhánh 3a
  showAddButtons();
}

function draftLine(item) {
  const about = [item.title, ...item.authors, `DDC ${item.ddc}`, `Cutter ${item.cutter}`].join(", ");
  const line = element(
    "li",
    {},
    element("span", {}, `${item.accession_no} ${about}`),
    rowButton("Bỏ", item.accession_no, () => inTurn(() => remove(item), showError)),
  );
  if (refused[item.accession_no]) line.append(element("p", { className: "wrong" }, refused[item.accession_no]));
  return line;
}

function showAddButtons() {
  for (const button of document.querySelectorAll("button[data-number]")) {
    button.disabled = items.some((item) => item.accession_no === button.dataset.number);
    button.textContent = button.disabled ? "Đã thêm vào phiếu" : "Thêm vào phiếu";
    button.setAttribute("aria-label", `${button.textContent} ${button.dataset.number}`);
  }
}

// Bước 2: hồ sơ bạn đọc và thông tin từng bản do máy chủ điền.
async function fillIn() {
  const query = new URLSearchParams(items.map((item) => ["copy", item.accession_no]));
  const filled = await api("GET", `/me/requests/preview?${query}`);
  $("draft-reader").textContent = [
    filled.reader_code, filled.reader_name, lowerFirst(filled.group_name), filled.unit,
  ].join(", ");
  items = filled.items;
  showDraft();
}

// ---- UC-03 bước 4, 5: gửi phiếu ----
async function send() {
  if (!items.length) return; // bấm đúp: lần sau phiếu đã gửi rồi
  if (!user) {
    location.assign(loginAddress());
    return;
  }
  $("send").disabled = true;
  try {
    const sent = await api("POST", "/me/requests", { copies: items.map((item) => item.accession_no) });
    items = [];
    showDraft();
    location.assign(`/mine?sent=${sent.request_id}`);
  } catch (error) {
    refused = error.code === "REQUEST_REFUSED" ? error.fields : {};
    note($("draft-message"), "warning", [error.message]);
    showDraft();
  }
}

$("send").addEventListener("click", () => inTurn(send, showError));

user = await showMenu({ openToAll: true });
$("draft").hidden = !mayAsk();
showDraft();
inTurn(search, showError);
if (user?.roles.includes("reader")) inTurn(fillIn, (error) => note($("draft-message"), "warning", [error.message]));
