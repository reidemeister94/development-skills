import { SHIPMENT_LABELS } from "@/utils/mappings/shipment";

type Shipment = {
  id: number;
  customer: string;
  carrier: string;
  destination: string;
  weight_t: number;
};

export default async function ShipmentsPage() {
  const response = await fetch(`${process.env.BACKEND_URL}/shipments`, { cache: "no-store" });
  const shipments: Shipment[] = await response.json();

  return (
    <main>
      <h1>{SHIPMENT_LABELS.title}</h1>
      <table>
        <thead>
          <tr>
            <th>{SHIPMENT_LABELS.customer}</th>
            <th>{SHIPMENT_LABELS.carrier}</th>
            <th>{SHIPMENT_LABELS.destination}</th>
            <th>{SHIPMENT_LABELS.weight}</th>
          </tr>
        </thead>
        <tbody>
          {shipments.map((shipment) => (
            <tr key={shipment.id}>
              <td>{shipment.customer}</td>
              <td>{shipment.carrier}</td>
              <td>{shipment.destination}</td>
              <td>{shipment.weight_t}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </main>
  );
}
