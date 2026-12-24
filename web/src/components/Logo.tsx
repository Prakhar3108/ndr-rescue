/** A parcel inside a speech bubble: the delivery is saved by a conversation. */
export function Logo({ size = 28 }: { size?: number }) {
  return (
    <span className="inline-flex items-center gap-2">
      <img src="/favicon.svg" alt="" width={size} height={size} />
      <span className="font-bold whitespace-nowrap">NDR Rescue</span>
    </span>
  );
}
