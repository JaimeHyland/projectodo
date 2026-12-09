// lib/permissions.ts
export type User = {
  username: string;
  isSuperuser: boolean;
  groups: string[];
  canViewCalendar?: boolean;
};

export function canViewCalendar(user: User | null) {
  return !!user && user.canViewCalendar === true;
}

export function canViewPress(user: User | null) {
  return (
    !!user &&
    (user.isSuperuser ||
      user.groups.includes('press') ||
      user.groups.includes('webmaster'))
  );
}

export function canViewAdminDashboard(user: User | null) {
  return (
    !!user &&
    (user.isSuperuser || user.groups.includes('webmaster'))
  );
}

export function canViewGuestbook() {
  return true;
}
