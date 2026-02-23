import { splitProps, type ComponentProps } from "solid-js"

import { cn } from "../../lib/solidui-utils"

type InputProps = ComponentProps<"input"> & { class?: string | undefined }

const Input = (props: InputProps) => {
  const [local, others] = splitProps(props, ["class", "type"])

  return (
    <input
      type={local.type ?? "text"}
      class={cn(
        "flex h-10 w-full border border-input bg-background px-3 py-2 text-sm ring-offset-background file:border-0 file:bg-transparent file:text-sm file:font-medium file:text-foreground placeholder:text-muted-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-50",
        local.class
      )}
      {...others}
    />
  )
}

export { Input }
export type { InputProps }
