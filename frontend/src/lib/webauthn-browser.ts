/**
 * Phase O: browser WebAuthn helpers (base64url <-> ArrayBuffer, availability, wrappers).
 *
 * Zero dependencies; used by /login (passkey login) and /settings/security (passkey
 * management). All functions degrade gracefully when WebAuthn is unavailable.
 */

export function isPasskeySupported(): boolean {
  return (
    typeof window !== "undefined" &&
    typeof window.PublicKeyCredential !== "undefined" &&
    typeof navigator !== "undefined" &&
    typeof navigator.credentials !== "undefined"
  );
}

export function base64urlToBuffer(value: string): ArrayBuffer {
  const normalized = value.replace(/-/g, "+").replace(/_/g, "/");
  const padded = normalized + "=".repeat((4 - (normalized.length % 4)) % 4);
  const binary = atob(padded);
  const bytes = new Uint8Array(binary.length);
  for (let i = 0; i < binary.length; i += 1) {
    bytes[i] = binary.charCodeAt(i);
  }
  return bytes.buffer;
}

export function bufferToBase64url(buffer: ArrayBuffer): string {
  const bytes = new Uint8Array(buffer);
  let binary = "";
  for (let i = 0; i < bytes.length; i += 1) {
    binary += String.fromCharCode(bytes[i]);
  }
  return btoa(binary).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}

function mapDescriptors(value: unknown): unknown {
  if (!Array.isArray(value)) return value;
  return value.map((item) => {
    if (item && typeof item === "object") {
      const descriptor = { ...(item as Record<string, unknown>) };
      if (typeof descriptor.id === "string") {
        descriptor.id = base64urlToBuffer(descriptor.id);
      }
      return descriptor;
    }
    return item;
  });
}

/** Convert server registration options JSON into the browser creation options. */
export function prepareCreationOptions(
  options: Record<string, unknown>,
): PublicKeyCredentialCreationOptions {
  const copy: Record<string, unknown> = { ...options };
  if (typeof copy.challenge === "string") copy.challenge = base64urlToBuffer(copy.challenge);
  if (copy.user && typeof copy.user === "object") {
    const user = { ...(copy.user as Record<string, unknown>) };
    if (typeof user.id === "string") user.id = base64urlToBuffer(user.id);
    copy.user = user;
  }
  copy.excludeCredentials = mapDescriptors(copy.excludeCredentials);
  return copy as unknown as PublicKeyCredentialCreationOptions;
}

/** Convert server login options JSON into the browser request options. */
export function prepareRequestOptions(
  options: Record<string, unknown>,
): PublicKeyCredentialRequestOptions {
  const copy: Record<string, unknown> = { ...options };
  if (typeof copy.challenge === "string") copy.challenge = base64urlToBuffer(copy.challenge);
  copy.allowCredentials = mapDescriptors(copy.allowCredentials);
  return copy as unknown as PublicKeyCredentialRequestOptions;
}

/** Serialize a WebAuthn credential to the JSON shape the backend expects. */
export function credentialToJson(credential: PublicKeyCredential): unknown {
  const maybe = credential as unknown as { toJSON?: () => unknown };
  if (typeof maybe.toJSON === "function") return maybe.toJSON();
  const response = credential.response as unknown as Record<string, unknown>;
  const serializedResponse: Record<string, unknown> = {
    clientDataJSON: bufferToBase64url(response.clientDataJSON as ArrayBuffer),
  };
  if (response.attestationObject) {
    serializedResponse.attestationObject = bufferToBase64url(
      response.attestationObject as ArrayBuffer,
    );
  }
  if (response.authenticatorData) {
    serializedResponse.authenticatorData = bufferToBase64url(
      response.authenticatorData as ArrayBuffer,
    );
  }
  if (response.signature) {
    serializedResponse.signature = bufferToBase64url(response.signature as ArrayBuffer);
  }
  if (response.userHandle) {
    serializedResponse.userHandle = bufferToBase64url(response.userHandle as ArrayBuffer);
  }
  return {
    id: credential.id,
    rawId: bufferToBase64url(credential.rawId),
    type: credential.type,
    response: serializedResponse,
  };
}

export async function createPasskeyCredential(options: Record<string, unknown>): Promise<unknown> {
  if (!isPasskeySupported()) throw new Error("当前浏览器不支持 Passkey");
  const credential = (await navigator.credentials.create({
    publicKey: prepareCreationOptions(options),
  })) as PublicKeyCredential | null;
  if (!credential) throw new Error("已取消 Passkey 创建");
  return credentialToJson(credential);
}

export async function getPasskeyCredential(options: Record<string, unknown>): Promise<unknown> {
  if (!isPasskeySupported()) throw new Error("当前浏览器不支持 Passkey");
  const credential = (await navigator.credentials.get({
    publicKey: prepareRequestOptions(options),
  })) as PublicKeyCredential | null;
  if (!credential) throw new Error("已取消 Passkey 登录");
  return credentialToJson(credential);
}
