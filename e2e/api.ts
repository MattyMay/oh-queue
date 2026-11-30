/** What the tests call on the backend, and the cookie that signs them in. */

export const DEV_USER_COOKIE = 'dev_user'

export const ME_URL = '/api/v1/auth/me'

/** The address that `docker-compose.yml` lists in `DEV_SUPERUSERS`. */
export const E2E_ADMIN = 'e2e-admin@example.test'
