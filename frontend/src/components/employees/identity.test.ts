import { expect, it, vi } from "vitest";
import { saveIdentity } from "./identity";

it("retries only an explicit name review after confirmation", async () => {
  const confirm = vi.spyOn(window, "confirm").mockReturnValueOnce(false).mockReturnValueOnce(true);
  try {
    const warning = Object.assign(new Error("Nama serupa"), { code: "employee_identity_review" });
    const save = vi.fn(async (reviewed: boolean) => {
      if (!reviewed) throw warning;
      return "separate";
    });
    await expect(saveIdentity(save)).rejects.toThrow("dibatalkan");
    expect(save).toHaveBeenCalledTimes(1);
    expect(await saveIdentity(save)).toBe("separate");
    expect(save.mock.calls).toEqual([[false], [false], [true]]);
    await expect(saveIdentity(async () => { throw new Error("conflict"); })).rejects.toThrow("conflict");
    expect(confirm).toHaveBeenCalledTimes(2);
  } finally {
    confirm.mockRestore();
  }
});
