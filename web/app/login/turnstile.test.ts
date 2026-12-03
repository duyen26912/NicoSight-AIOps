import { describe, expect, it } from "vitest";

import { ApiError } from "@/lib/api";
import { mocks } from "@/lib/mocks";

import { loginFailure } from "./login-errors";
import { CAPTCHA_BROKEN, CAPTCHA_FAILED, CAPTCHA_PENDING, captchaBlock, turnstileSiteKey } from "./turnstile";

describe("turnstile", () => {
  it("needs the widget only when backend says enabled with a site key", () => {
    expect(turnstileSiteKey(mocks.turnstile.enabled)).toBe("1x00000000000000000000AA");
    expect(turnstileSiteKey(mocks.turnstile.disabled)).toBeNull();
    expect(turnstileSiteKey(null)).toBeNull();
    expect(turnstileSiteKey({ enabled: true, site_key: null })).toBeNull();
    expect(turnstileSiteKey({ enabled: true, site_key: "  " })).toBeNull();
  });

  it("blocks submit until a token exists, with a different message when the widget is broken", () => {
    expect(captchaBlock(null, null, false)).toBeNull();
    expect(captchaBlock("key", "tok", false)).toBeNull();
    expect(captchaBlock("key", null, false)).toEqual({ banner: CAPTCHA_PENDING });
    expect(captchaBlock("key", null, true)).toEqual({ banner: CAPTCHA_BROKEN });
  });

  it("shows CAPTCHA_FAILED from backend as a banner, not on the password field", () => {
    const err = new ApiError(401, "CAPTCHA_FAILED", mocks.errors.CAPTCHA_FAILED.error.message);
    expect(loginFailure(err)).toEqual({ banner: CAPTCHA_FAILED });
  });
});
