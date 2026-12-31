export const employmentLabels: Record<string, string> = {
  draft: "Draf", onboarding: "Onboarding", active: "Aktif", on_leave: "Cuti",
  suspended: "Ditangguhkan", exiting: "Proses keluar", terminated: "Berhenti", archived: "Diarsipkan",
};

export const readinessLabels: Record<string, string> = {
  employment_blocked: "Status kerja belum memenuhi syarat",
  missing_placement: "Perlu lokasi utama aktif",
  missing_account: "Perlu akun aktif",
  pending_review: "Menunggu pemeriksaan kesiapan",
};

export async function saveIdentity<T>(save: (reviewed: boolean) => Promise<T>) {
  try {
    return await save(false);
  } catch (error) {
    if (!(error instanceof Error) || !("code" in error) || error.code !== "employee_identity_review") throw error;
    if (!window.confirm(error.message + "\n\nSudah memeriksa dan memastikan ini orang yang berbeda? Data tidak akan digabungkan.")) {
      throw new Error("Penyimpanan dibatalkan. Periksa direktori sebelum melanjutkan.");
    }
    return save(true);
  }
}
