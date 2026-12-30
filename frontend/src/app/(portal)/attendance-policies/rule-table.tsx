import { display, fields, source, type Effective, type Rules } from "./policy";

export function RuleTable({
  rules,
  previous,
  effective,
}: {
  rules: Rules;
  previous?: Rules;
  effective?: Effective;
}) {
  return (
    <div className="overflow-x-auto rounded-lg border">
      <table className="w-full text-left text-sm">
        <thead className="bg-slate-50 text-xs text-slate-600">
          <tr>
            <th className="p-3">Aturan</th>
            {previous && <th className="p-3">Sebelumnya</th>}
            <th className="p-3">{previous ? "Usulan" : "Nilai"}</th>
            {effective && <th className="p-3">Sumber</th>}
          </tr>
        </thead>
        <tbody className="divide-y">
          {Object.entries(fields).map(([key, [label]]) => {
            if (!(key in rules) && !(previous && key in previous)) return null;
            const changed = previous && rules[key] !== previous[key];
            return (
              <tr key={key} className={changed ? "bg-blue-50 text-blue-950" : ""}>
                <td className="p-3">{label}</td>
                {previous && <td className="p-3">{display(key, previous[key])}</td>}
                <td className="p-3 font-medium">{display(key, rules[key])}</td>
                {effective && <td className="p-3 text-xs">{source(effective, key)}</td>}
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
