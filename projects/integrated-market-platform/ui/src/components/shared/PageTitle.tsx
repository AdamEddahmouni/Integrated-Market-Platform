import { createContext, useContext, type HTMLAttributes } from "react";

export const EmbeddedPage = createContext(false);

export function PageTitle(props: HTMLAttributes<HTMLHeadingElement>) {
  const Heading = useContext(EmbeddedPage) ? "h2" : "h1";
  return <Heading {...props} />;
}
