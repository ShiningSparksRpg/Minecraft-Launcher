# SPARKY LAUNCHER — Update 13: Microsoft account integration

## Implemented

- Microsoft OAuth 2.0 Authorization Code flow with PKCE and a temporary loopback callback.
- Browser-based sign-in; the launcher never asks for or receives the Microsoft password.
- Xbox Live authentication, XSTS authorization, Minecraft Services login.
- Minecraft Java entitlement check and retrieval of the official Java profile (name/UUID).
- Multiple Microsoft accounts in a local account list; account secrets remain in Windows Credential Manager through `keyring`.
- Refresh-token rotation and refresh of the Minecraft session before launching when the token is near expiry.
- UI actions to sign in, refresh the account list and remove a saved account.
- The game engine does not silently downgrade a recognized Microsoft account to offline mode when its session refresh fails.

## Required Microsoft app registration (not included in this source archive)

A real Microsoft Entra application Client ID is required. Register a public/native desktop application that supports personal Microsoft accounts and loopback redirect authentication. Enable public client flows if the portal requires it. The launcher uses the `consumers` authority and requests `XboxLive.signin offline_access`. Enter the Client ID in the launcher when selecting **Войти через Microsoft**.

Do not add a client secret to this desktop application. Do not enter a Microsoft password into the launcher. Authentication opens the official Microsoft login page in the system browser.

## Important limitations

- A Client ID has not been supplied or registered by the project owner, so a real Microsoft login cannot be completed in this development environment.
- Live Microsoft/Xbox/Minecraft service calls and the Windows Credential Manager have not been exercised here. Unit tests cover local validation and selected error paths only.
- Skin upload remains a local CustomSkinLoader file operation; it does not upload a skin to the official Minecraft profile. Official skin changes require a separate supported Minecraft Services workflow.
- Sparky Monitoring account linking is not included; it requires the site's approved OAuth/API contract.

## Install / verify on Windows 10/11

```powershell
py -m pip install -r requirements.txt
py -m compileall .
py -m unittest discover -s tests -v
```

The `keyring` package uses Windows Credential Manager. On non-Windows systems the official-account flow intentionally cannot persist credentials.
