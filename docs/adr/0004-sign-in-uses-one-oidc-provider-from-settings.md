# Sign-in uses one OpenID Connect provider, set in the settings

The app signs people in through one OpenID Connect provider. The settings name
it: the provider's discovery URL, the client ID, and the client secret. The code
does not name a provider. Another institution can then deploy the app with its
own provider, and write no code. The app reads only the standard claims, such as
the email address and the names. It reads them from the provider's userinfo
endpoint, because an ID token can leave claims out.

The backend runs the authorization code flow as a confidential client. It sends
the client secret with HTTP Basic, and it uses PKCE. The browser never holds a
token from the provider. After the callback, the app uses its own session
cookie. It asks for no refresh token, because it does not call the provider
again.

The routes do not hold a provider name: the callback is `/api/v1/auth/callback`.
Each deployment registers that URI with its provider.

## Considered Options

- **Google only.** Google gives only its standard claims. It cannot give a
  university's own data, such as a student's ID number. An institution without
  Google accounts cannot use the app.
- **A provider in code for each institution.** Each deployment writes and keeps
  its own sign-in code. The differences between providers that support OpenID
  Connect are in their settings, not in the flow.
- **More than one provider at a time, with a name in each route.** No deployment
  needs a second provider. A name in the route is also in each registered
  redirect URI, so a rename means a change at the provider too.
- **SAML.** Universities often offer it, but it is XML, and it needs more code.
  Most providers that offer SAML also offer OpenID Connect.
- **A public client in the browser.** The browser would hold the tokens, and a
  cross-site script could take them. The backend already holds the session.

## Consequences

- A deployment changes provider by changing its settings.
- The provider must support the authorization code flow, PKCE with `S256`, and
  the standard claims. A provider that names the claims differently needs a
  change to the code.
- The sign-in code reads only the standard claims. A feature that needs a claim
  that only one institution gives, such as a student ID, reads it apart from
  them.
- When the session expires, the user signs in again.
