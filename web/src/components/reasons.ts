import { Banknote, CalendarClock, MapPin, PhoneOff, Undo2, type LucideIcon } from "lucide-react";

/** One picture per failure reason, the same on the front page and on the desk. */
export const REASON_ICON: Record<string, LucideIcon> = {
  CUSTOMER_NOT_REACHABLE: PhoneOff, ADDRESS_ISSUE: MapPin, FUTURE_DELIVERY_REQUESTED: CalendarClock, COD_NOT_READY: Banknote, CUSTOMER_REFUSED: Undo2,
};
