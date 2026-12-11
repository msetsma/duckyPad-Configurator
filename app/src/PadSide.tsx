// The fixed hardware of the drawn pad (F18 R4), after the upstream key maps (mockup D, docs/ui-redesign/mockups/d-mixed.html):
// the case's right column with the USB-C port, the two knobs, the OLED and the minus and plus buttons, and the
// expansion port on the Pro's right side. Only a picture: every slot the user edits is a button in ProfileGrid.

interface PadSideProps {
  pro: boolean;
  /** The profile name, which the OLED shows. */
  name: string;
  /** The knob whose action is selected (1 upper, 2 lower), or null. */
  knob: 1 | 2 | null;
}

export function PadSide({ pro, name, knob }: PadSideProps) {
  return (
    <div className="side" aria-hidden="true">
      <span className="usb" />
      {pro && <span className="pad-knob k1" data-on={knob === 1 || undefined} />}
      {pro && <span className="pad-knob k2" data-on={knob === 2 || undefined} />}
      <span className="oled"><span className="oled-screen"><span className="oled-title">{name}</span></span></span>
      <span className="hw minus" data-sign="−" />
      <span className="hw plus" data-sign="+" />
      {pro && <span className="exp-port" />}
    </div>
  );
}
