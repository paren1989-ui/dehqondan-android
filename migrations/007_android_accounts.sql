CREATE TABLE IF NOT EXISTS android_accounts (
  uid bigint PRIMARY KEY REFERENCES users(id), phone text NOT NULL UNIQUE CHECK (phone ~ '^\+998[0-9]{9}$'),
  secret_hash text NOT NULL, region text NOT NULL, district text NOT NULL, updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS android_challenges (
  sid text PRIMARY KEY, link text UNIQUE, purpose text NOT NULL CHECK(purpose IN ('register','reset')),
  phone text NOT NULL, secret_hash text NOT NULL, full_name text, region text, district text, role text,
  uid bigint, username text, verified_contact boolean NOT NULL DEFAULT false,
  credential_version timestamptz, otp_hash text, otp_until timestamptz, tries int NOT NULL DEFAULT 0,
  expires timestamptz NOT NULL DEFAULT now()+interval '15 minutes'
);
CREATE INDEX IF NOT EXISTS android_challenges_exp ON android_challenges(expires);
CREATE TABLE IF NOT EXISTS android_auth_limits (
  bucket text PRIMARY KEY, hits int NOT NULL, until_at timestamptz NOT NULL
);
ALTER TABLE products ADD COLUMN IF NOT EXISTS category text NOT NULL DEFAULT 'Boshqa';
