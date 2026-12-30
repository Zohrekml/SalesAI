export type Shop = {
  id: number;
  slug: string;
  name: string;
  tone_style: string;
  owner_email: string | null;
  logo_url: string | null;
  description: string;
  categories: string[];
  support_info: string;
  welcome_message: string;
  smart_engagement_enabled: boolean;
  starter_messages: string[];
  specialties: string[];
  communication_rules: string;
  onboarding_completed_at?: string | null;
};

export type Faq = { id: number; question: string; answer: string };

export type Product = {
  id: number;
  slug: string;
  title: string;
  category: string;
  description: string;
  price: number;
  purchase_url: string;
  stock: number;
  image_url: string | null;
  attributes: Record<string, string>;
  tags: string[];
};

export type ConversationSummary = {
  id: number;
  telegram_user_id: number | null;
  channel: string;
  mode: string;
  product_title: string | null;
  message_count: number;
  created_at: string;
};

export type ConversationMessage = {
  role: string;
  content: string;
  created_at: string;
};
