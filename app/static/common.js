// Dùng chung cho mọi trang: gọi API, hiện thông báo, viết ngày kiểu Việt Nam, menu, phiếu đang soạn.

export const $ = (id) => document.getElementById(id);
export const typed = (input) => input.value.trim().toUpperCase();
export const dateText = (iso) => (iso ? iso.split("-").reverse().join("/") : "không giới hạn");
export const timeText = (iso) => `${dateText(iso.slice(0, 10))} ${iso.slice(11, 16)}`;
export const lowerFirst = (text) => text.charAt(0).toLowerCase() + text.slice(1);

// Tạo một thẻ HTML. Chữ đưa vào luôn là chữ thường, nên dữ liệu trong CSDL không bao giờ chạy được như mã.
export function element(tag, properties, ...children) {
  const made = Object.assign(document.createElement(tag), properties);
  made.append(...children);
  return made;
}

// Nút lặp lại ở nhiều dòng: người dùng trình đọc màn hình cần nghe nút này là của dòng nào.
export function rowButton(text, of, onclick) {
  const button = element("button", { type: "button", onclick }, text);
  button.setAttribute("aria-label", `${text} ${of}`);
  return button;
}

// Tên ngắn của loại tài liệu, đúng thứ tự trong WF-1.
const TYPES = { GT: "Giáo trình", CN: "Chuyên ngành", TK: "Tham khảo", BTC: "Báo, tạp chí" };
const TYPE_ORDER = Object.keys(TYPES);
export const typeName = (row) => TYPES[row.type_code] ?? row.type_name;
export const inTypeOrder = (rows) =>
  rows.toSorted((a, b) => TYPE_ORDER.indexOf(a.type_code) - TYPE_ORDER.indexOf(b.type_code));

// Kết quả của từng tài liệu trong phiếu yêu cầu.
export const RESULTS = { searching: "đang tìm", picked: "đã lấy", not_found: "không tìm thấy" };

// ---- Gọi API ----
// Lỗi do API trả về: message để hiện, fields nói ô nào sai và sai vì sao.
export class ApiError extends Error {
  constructor({ code, message, fields }) {
    super(message);
    this.code = code;
    this.fields = fields;
  }
}

const NO_CONNECTION = {
  code: "NO_CONNECTION",
  message: "Không kết nối được máy chủ. Kiểm tra lại rồi bấm lần nữa, hệ thống không ghi trùng.",
  fields: {},
};

async function call(method, path, body) {
  let response, data;
  try {
    response = await fetch(`/api/v1${path}`, {
      method,
      cache: "no-store",
      headers: body ? { "Content-Type": "application/json" } : {},
      body: body ? JSON.stringify(body) : undefined,
    });
    data = await response.json();
  } catch {
    throw new ApiError(NO_CONNECTION);
  }
  if (!response.ok) throw new ApiError(data.error);
  return data;
}

// Chưa đăng nhập, hoặc phiên hết hạn giữa chừng, thì sang trang đăng nhập rồi quay lại đúng chỗ này.
export async function api(method, path, body) {
  try {
    return await call(method, path, body);
  } catch (error) {
    if (error.code !== "NOT_LOGGED_IN") throw error;
    location.assign(loginAddress());
    return new Promise(() => {}); // trang sắp đổi, việc đang làm dừng ở đây
  }
}

export const loginAddress = () =>
  `/login?next=${encodeURIComponent(location.pathname + location.search).replaceAll("%2F", "/")}`;

// ---- Thông báo ----
// Hiện các dòng chữ trong một khung; không có dòng nào thì khung biến mất.
export function note(box, kind, lines) {
  box.className = lines.length ? `note ${kind}` : "";
  box.replaceChildren(...lines.map((line) => element("p", {}, line)));
}

// Các việc xếp hàng chạy lần lượt: quét liền năm cuốn hay bấm đúp thì việc sau chờ việc trước xong.
let queue = Promise.resolve();
export function inTurn(work, onError) {
  queue = queue.then(work).catch(onError);
}

// ---- Phiếu đang soạn ----
// Nằm trong trình duyệt đến khi gửi. Đóng tab hoặc đăng xuất là hết, hợp với máy dùng chung ở thư viện.
export const draft = {
  read: () => JSON.parse(sessionStorage.getItem("phieu-dang-soan") ?? "[]"),
  write: (items) => sessionStorage.setItem("phieu-dang-soan", JSON.stringify(items)),
};

// ---- Menu theo vai trò (UF-1) ----
// Ở đây chỉ để khỏi hiện lối vào không mở được. Máy chủ mới là nơi quyết định ai mở được trang nào.
const PAGES = [
  { path: "/search", name: "Tra cứu tài liệu", role: "reader" },
  { path: "/mine", name: "Phiếu yêu cầu của tôi", role: "reader" },
  { path: "/queue", name: "Vào kho tìm tài liệu", role: "staff" },
  { path: "/lend", name: "Làm thủ tục cho mượn", role: "staff" },
  { path: "/return", name: "Trả tài liệu", role: "staff" },
];

export const pagesOf = (user) => PAGES.filter((page) => user?.roles.includes(page.role));

// Vẽ menu rồi trả về người đang đăng nhập. Trang ai cũng mở được (openToAll) thì có thể là null.
export async function showMenu({ openToAll = false } = {}) {
  const nav = document.querySelector("nav");
  let user;
  try {
    user = await (openToAll ? call("GET", "/session") : api("GET", "/session"));
  } catch (error) {
    if (error.code !== "NOT_LOGGED_IN") {
      nav.replaceChildren(element("span", { id: "who" }, error.message));
      return null;
    }
    user = null;
  }
  const mine = pagesOf(user);
  const links = PAGES.filter((page) => mine.includes(page) || page.path === location.pathname).map((page) => {
    const link = element("a", { href: page.path }, page.name);
    if (page.path === location.pathname) link.setAttribute("aria-current", "page");
    return link;
  });
  const who = element("span", { id: "who" }, user ? user.full_name + (user.roles.includes("staff") ? " (CBTV)" : "") : "");
  const door = user
    ? element("button", { type: "button", className: "link", onclick: () => logOut(who) }, "Đăng xuất")
    : element("a", { href: loginAddress() }, "Đăng nhập");
  nav.replaceChildren(...links, who, door);
  return user;
}

async function logOut(who) {
  try {
    await call("DELETE", "/session");
  } catch (error) {
    if (error.code !== "NOT_LOGGED_IN") {
      who.textContent = `Chưa đăng xuất được. ${error.message}`;
      return;
    }
  }
  draft.write([]);
  location.assign("/login");
}
