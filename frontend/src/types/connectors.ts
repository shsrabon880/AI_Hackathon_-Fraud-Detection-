export interface DirectoryCountry {
  country_code: string;
  official_name: string;
  display_name: string;
  flag_emoji: string;
  currency_code: string;
  official_languages: string[];
  localized_names: Record<string, string>;
  regulator_name: string;
  regulator_url: string;
  open_banking_framework: string;
  total_institutions: number;
  supported_institutions: number;
  is_language_priority?: boolean;
}

export interface ConnectionProviderInfo {
  provider_name: string;
  integration_type: string;
  api_availability: boolean;
  sandbox_availability: boolean;
  production_availability: boolean;
  documentation_url: string | null;
  oauth_authorize_url: string | null;
  integration_status: string;
  supported_scopes: string[];
  notes: string;
}

export interface ConnectedAccount {
  id: number;
  institution_id: string;
  institution_name: string;
  short_name: string;
  institution_type: string;
  logo_source: string | null;
  logo_verified: boolean;
  country_code: string;
  country_name: string;
  country_flag: string;
  masked_account_reference: string;
  account_type: string;
  authorization_status: "Connected" | "Disconnected" | "Revoked" | "Pending";
  granted_permissions: string[];
  token_active: boolean;
  is_sandbox: boolean;
  last_sync_at: string | null;
  created_at: string;
  revoked_at: string | null;
}

export interface DirectoryInstitution {
  institution_id: string;
  legacy_code: string | null;
  country_code: string;
  country_name: string;
  country_flag: string;
  official_name: string;
  short_name: string;
  institution_type: string;
  official_website: string;
  support_website: string;
  support_contact: string;
  logo_source: string | null;
  logo_verified: boolean;
  official_data_source: string;
  verification_status: string;
  last_verified_date: string;
  account_types: string[];
  connectable: boolean;
  connection_status: string;
  connected_account: ConnectedAccount | null;
  provider: ConnectionProviderInfo;
  security_notice: string;
}

export interface OAuthAuthorizeChallenge {
  state: string;
  institution_id: string;
  institution_name: string;
  authorization_mode: "sandbox_oauth2" | "production_oauth2";
  is_sandbox: boolean;
  provider_name: string;
  official_authorization_url: string;
  account_type: string;
  masked_account_reference: string;
  requested_permissions: string[];
  security_notice: string;
}
