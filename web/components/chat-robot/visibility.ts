// Trang nào có robot trợ lý nổi (góc dưới phải). Ẩn ở:
// - /agent: đã là trang chat với cùng agent.
// - chi tiết incident (/incidents/<id>): trang có ô hỏi nhanh và khung chat riêng, gửi kèm ngữ cảnh incident, giữ nguyên.
// Trang chào mừng "/" và /login không có khung app nên không cần xét ở đây.
export function showChatRobot(pathname: string): boolean {
  const path = pathname.replace(/\/+$/, "") || "/";
  if (path === "/agent" || path.startsWith("/agent/")) return false;
  if (/^\/incidents\/[^/]+/.test(path)) return false;
  return true;
}
