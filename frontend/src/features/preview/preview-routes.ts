import {
  Bell,
  Bookmark,
  Building2,
  ClipboardCheck,
  FileCheck2,
  Files,
  FolderKanban,
  LayoutDashboard,
  ListFilter,
  LogIn,
  Search,
  Settings,
  Sparkles,
  UserRoundPlus,
} from 'lucide-react';

export const screens = {
  overview: { label: 'Overview', Icon: LayoutDashboard },
  explore: { label: 'Explore tenders', Icon: Search },
  recommended: { label: 'Recommended tenders', Icon: ListFilter },
  saved: { label: 'Saved tenders', Icon: Bookmark },
  bids: { label: 'Bid workspaces', Icon: FolderKanban },
  vault: { label: 'Document vault', Icon: Files },
  eligibility: { label: 'Eligibility assessment', Icon: ClipboardCheck },
  audit: { label: 'Bid risk audit', Icon: FileCheck2 },
  assistant: { label: 'AI assistant', Icon: Sparkles },
  notifications: { label: 'Notifications', Icon: Bell },
  profile: { label: 'Business profile', Icon: Building2 },
  settings: { label: 'Settings', Icon: Settings },
  login: { label: 'Login', Icon: LogIn },
  register: { label: 'Registration', Icon: UserRoundPlus },
  onboarding: { label: 'Onboarding', Icon: ClipboardCheck },
} as const;

export type PreviewScreen = keyof typeof screens;
export const navigation = Object.keys(screens) as PreviewScreen[];

export function previewHref(screen: PreviewScreen) {
  return screen === 'overview' ? '/preview' : '/preview/' + screen;
}
