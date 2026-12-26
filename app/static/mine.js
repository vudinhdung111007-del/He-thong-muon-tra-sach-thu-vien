// Trang Phiếu yêu cầu của tôi (WF-4): kết quả tìm từng tài liệu trong các phiếu đã gửi (UC-03 bước 6).

import { $, RESULTS, api, element, note, showMenu, timeText } from "./common.js";

const STATES = { processing: "đang xử lý", ready: "sẵn sàng nhận", closed: "đã đóng", cancelled: "đã hủy" };

function show(request) {
  const { request_id, requested_at, status, items } = request;
  const box = element(
    "section",
    { className: `request ${status}` },
    element(
      "div",
      { className: "row ends" },
      element("h2", {}, `Phiếu ${request_id}, gửi ${timeText(requested_at)}`),
      element("span", { className: "state" }, STATES[status]),
    ),
    element("table", {}, element("tbody", {}, ...items.map(row))),
  );
  const next = whatNext(request);
  if (next) box.append(next);
  return box;
}

const row = (item) =>
  element(
    "tr",
    {},
    element("td", {}, item.accession_no),
    element("td", {}, item.title),
    element("td", {}, RESULTS[item.result]),
  );

// Bạn đọc cần làm gì tiếp với phiếu này; null là không cần làm gì.
function whatNext({ status, items }) {
  const some = (result) => items.some((item) => item.result === result);
  if (status === "processing") {
    return element("p", { className: "hint" }, "Thư viện đang tìm. Tải lại trang để xem kết quả mới.");
  }
  if (status === "ready") {
    const missing = some("not_found") ? " Cuốn không tìm thấy: tra cứu lại, chọn bản khác." : "";
    return element("p", { className: "note success" }, `Mời mang thẻ đến phòng 104 nhà A4 để nhận.${missing}`);
  }
  if (status === "closed" && !some("picked")) {
    return element("p", { className: "note warning" }, "Không tìm thấy cuốn nào nên phiếu đã đóng. Hãy tra cứu lại, chọn bản khác.");
  }
  return null;
}

async function load() {
  const requests = await api("GET", "/me/requests");
  $("requests").replaceChildren(...requests.map(show));
  if (!requests.length) {
    $("requests").replaceChildren(
      element("p", {}, "Bạn chưa gửi phiếu nào. ", element("a", { href: "/search" }, "Tra cứu tài liệu"), " rồi thêm vào phiếu."),
    );
  }
  // Vừa gửi xong thì trang Tra cứu tài liệu đưa sang đây kèm số phiếu.
  const sent = Number(new URLSearchParams(location.search).get("sent"));
  if (requests.some((request) => request.request_id === sent)) {
    note($("message"), "success", [
      `Đã gửi phiếu số ${sent}. Khi phiếu “sẵn sàng nhận” thì mang thẻ đến phòng 104 nhà A4 để nhận tài liệu.`,
    ]);
  }
  history.replaceState(null, "", "/mine"); // tải lại trang thì không báo lại lần nữa
}

const user = await showMenu();
if (user) document.querySelector("h1").textContent = `Phiếu yêu cầu của tôi • ${user.full_name}`;
load().catch((error) => note($("message"), "warning", [error.message]));
