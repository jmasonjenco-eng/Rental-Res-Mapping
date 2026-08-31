# Rental Res Mapping

An internal Olympic Peninsula mapping interface for PoR rental reservations, plus a Google My Maps CSV exporter. Both outputs intentionally omit customer names, phone numbers, and account numbers.

## Map interface

Start the mapping server, then open `http://localhost:8000`:

```powershell
python server.py
```

The interface calls PoR directly, centers on the Olympic Peninsula, and supports three location modes:

- `Delivery`: delivery reservations using their delivery address.
- `Customer address`: reservations using their customer address.
- `Both`: delivery address where that transaction has one; otherwise its customer address.

It defaults to mapping only ZIP codes beginning with `983`, keeping the analysis focused on the Olympic Peninsula; uncheck that filter when a wider service-area view is needed.

The server stores PoR date-range responses and geocoding results, including no-match results, in `cache.sqlite3`. This cache is shared by all browsers using the local server and is retained between server restarts.

## CapRover deployment

The repository includes a `Dockerfile` and `captain-definition`. Create a CapRover app, deploy this repository through the Captain Definition deployment method, and set the container HTTP port to `8000` in the app configuration.

Mount persistent storage at `/app` or provide `/app/cache.sqlite3` as a persistent path so cached reservations and geocodes survive container replacement. The application must be able to resolve `operations-node-red.captain.hart.local` from the CapRover host or container network.

## Run

From this folder, run:

```powershell
python build_map_data.py --start 2025-01-01 --end 2025-12-31
```

The script writes a CSV and data-quality report under `output/`. It maps the delivery address for delivery contracts and the customer address for all other rentals. PO boxes, incomplete addresses, test records, and malformed records are omitted and counted in the report.

## Google My Maps

1. Go to Google My Maps and create a new map.
2. Select **Import** for a map layer, then choose the generated CSV.
3. Select `location` as the position column.
4. Select `contract_number` or `service_type` as the title column.

Use the `service_type` column to style deliveries separately from pickup rentals. For marketing analysis, use the map internally or aggregate the records by ZIP/city before sharing.