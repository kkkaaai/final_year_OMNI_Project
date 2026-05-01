export interface WebhookConfig {
  url: string;
  authHeader?: string;
}

export const defaultWebhookConfig: WebhookConfig = {
  url: '',
};
