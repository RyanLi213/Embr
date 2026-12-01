import {afterEach, beforeEach, describe, expect, it, vi} from "vitest";

import {movedLaterFor, moveLater} from "./move-later";
    
describe("move-later", () => {
    beforeEach(() => {
        localStorage.clear();
    });

    afterEach(() => {
        vi.restoreAllMocks();
    });

    it("gives back the session that tapped Not now", () => {
        moveLater("session_1");

        expect(movedLaterFor()).toBe("session_1");
    });

    it("gives nothing when nobody has tapped Not now", () => {

        expect(movedLaterFor()).toBeNull();
    });
    it("doesn't crash when the browser blocks storage", () => {
        vi.spyOn(Storage.prototype, "getItem").mockImplementation(() => {
            throw new Error("storage is blocked");
        });
        vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
            throw new Error("storage is blocked");
        });

        moveLater("session_1");
        
        expect(movedLaterFor()).toBeNull();
    });
})  