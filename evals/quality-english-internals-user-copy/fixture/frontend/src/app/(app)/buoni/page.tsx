import { BUONO_LABELS } from "@/utils/mappings/buono";

type Buono = {
  id: number;
  shipment_id: number;
  carrier: string;
  destination: string;
  weight_t: number;
  confirmed: boolean;
};

export default async function BuoniPage() {
  const response = await fetch(`${process.env.BACKEND_URL}/buoni`, { cache: "no-store" });
  const buoni: Buono[] = await response.json();

  return (
    <main>
      <h1>{BUONO_LABELS.title}</h1>
      <table>
        <thead>
          <tr>
            <th>{BUONO_LABELS.id}</th>
            <th>{BUONO_LABELS.carrier}</th>
            <th>{BUONO_LABELS.destination}</th>
            <th>{BUONO_LABELS.weight}</th>
          </tr>
        </thead>
        <tbody>
          {buoni.map((buono) => (
            <tr key={buono.id}>
              <td>{buono.id}</td>
              <td>{buono.carrier}</td>
              <td>{buono.destination}</td>
              <td>{buono.weight_t}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </main>
  );
}
