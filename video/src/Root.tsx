import { Composition } from "remotion";
import { Demo, totalFrames } from "./Demo";

export const RemotionRoot: React.FC = () => {
  return (
    <Composition id="SandboxDemo" component={Demo} durationInFrames={totalFrames} fps={30} width={1920} height={1080} />
  );
};
