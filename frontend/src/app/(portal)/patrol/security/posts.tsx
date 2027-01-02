import { Button } from "@/components/ui/button";

export type Post = {
  id: string;
  name: string;
  critical: boolean;
  minimum: number;
  filled: number;
  shortage: number;
  version: number;
  instructions: string;
  interval_minutes: number;
  method: "leader" | "attendance";
  people: { assignment_id: string; name: string; confirmed: boolean }[];
};
export type Save = (
  path: string,
  body?: unknown,
  method?: "POST" | "PUT",
) => void;
export const field = "rounded-md border border-slate-300 px-2 py-2 text-sm";
export const panel = "rounded-lg border border-line bg-white p-4 space-y-3";

export function Posts({ posts, save }: { posts: Post[]; save: Save }) {
  if (!posts.length) return <p>Belum ada pos aktif di lokasi ini.</p>;
  return (
    <div className="grid items-start gap-3 lg:grid-cols-2">
      {posts.map((p) => (
        <section key={p.id} className={panel}>
          <h2 className="font-semibold">
            {p.name} {p.critical && "· Kritis"}
          </h2>
          <p className={p.shortage ? "text-red-800" : "text-green-800"}>
            {p.people.length} hadir di lokasi · {p.filled}/{p.minimum} di pos ·{" "}
            {p.shortage} kurang
          </p>
          <p>{p.instructions}</p>
          {p.people.map((a) => (
            <div
              key={a.assignment_id}
              className="flex items-center justify-between gap-2"
            >
              {a.name}
              {a.confirmed ? (
                " · Terisi"
              ) : (
                <Button onClick={() => save("confirm/" + a.assignment_id)}>
                  Konfirmasi di pos
                </Button>
              )}
            </div>
          ))}
          <details>
            <summary className="cursor-pointer text-sm font-semibold">
              Pengaturan pos
            </summary>
            <form
              key={p.version}
              className="mt-3 grid gap-3"
              onSubmit={(e) => {
                e.preventDefault();
                const f = new FormData(e.currentTarget);
                save(
                  "posts/" + p.id,
                  {
                    version: p.version,
                    minimum: Number(f.get("minimum")),
                    method: f.get("method"),
                    critical: f.has("critical"),
                    interval_minutes: Number(f.get("interval_minutes")),
                    instructions: f.get("instructions"),
                  },
                  "PUT",
                );
              }}
            >
              <label>
                Minimum petugas{" "}
                <input
                  name="minimum"
                  className={field}
                  type="number"
                  defaultValue={p.minimum}
                  min={1}
                  max={100}
                  required
                />
              </label>
              <label>
                Metode{" "}
                <select name="method" className={field} defaultValue={p.method}>
                  <option value="attendance">Kehadiran lokasi</option>
                  <option value="leader">Konfirmasi pimpinan</option>
                </select>
              </label>
              <label>
                Konfirmasi ulang dalam menit (0 sekali){" "}
                <input
                  className={field}
                  name="interval_minutes"
                  type="number"
                  min={0}
                  max={720}
                  defaultValue={p.interval_minutes}
                />
              </label>
              <label>
                <input
                  type="checkbox"
                  defaultChecked={p.critical}
                  name="critical"
                />{" "}
                Pos kritis
              </label>
              <textarea
                className={field}
                name="instructions"
                aria-label="Instruksi pos"
                placeholder="Instruksi pos"
                defaultValue={p.instructions}
                maxLength={500}
              />
              <Button>Simpan aturan</Button>
            </form>
          </details>
        </section>
      ))}
    </div>
  );
}
