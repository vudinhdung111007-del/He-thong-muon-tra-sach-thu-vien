import { $, api, draft, note, pagesOf } from "./common.js";

const next = new URLSearchParams(location.search).get("next") ?? "/";
const page = next.split("?")[0];

if (page === "/search") {
  if (draft.read().length) note($("message"), "success", ["Đăng nhập để gửi phiếu. Phiếu đang soạn vẫn còn."]);
} else if (page !== "/") {
  note($("message"), "warning", ["Chưa đăng nhập, hoặc phiên làm việc đã hết hạn. Đăng nhập để mở tiếp trang vừa rồi."]);
}

$("login").addEventListener("submit", async (event) => {
  event.preventDefault();
  const button = event.target.querySelector("button");
  button.disabled = true;
  try {
    const user = await api("POST", "/session", {
      username: $("username").value,
      password: $("password").value,
    });
    // Chỉ quay lại trang của đúng vai trò này, không theo địa chỉ lạ. Còn lại để máy chủ chọn trang đầu.
    location.assign(pagesOf(user).some((mine) => mine.path === page) ? next : "/");
  } catch (error) {
    note($("message"), "warning", [error.message]);
    $("password").value = "";
    $("password").focus();
    button.disabled = false;
  }
});
