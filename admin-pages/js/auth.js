// 실제 접근 제한은 app/admin.py에서 수행합니다.
export const requireAdmin = async () => ({mode:'local-development'});
