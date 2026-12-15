import { useQuery } from "@tanstack/react-query";
import { fetchGeocode } from "../api/client";
import { useDebounce } from "./useDebounce";

export function useGeocode(query: string, enabled = true) {
  const debounced = useDebounce(query.trim(), 300);

  return useQuery({
    queryKey: ["geocode", debounced],
    queryFn: ({ signal }) => fetchGeocode(debounced, signal),
    enabled: enabled && debounced.length >= 2,
    staleTime: 5 * 60 * 1000,
    retry: 1,
  });
}
