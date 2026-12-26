import type { JSX, ValidComponent } from "solid-js"
import { Show, createSignal, onCleanup, onMount, splitProps } from "solid-js"
import { Portal } from "solid-js/web"

import type { PolymorphicProps } from "@kobalte/core/polymorphic"
import * as ToastPrimitive from "@kobalte/core/toast"
import type { VariantProps } from "class-variance-authority"
import { cva } from "class-variance-authority"

import { cn } from "../lib/cn"
import { toSolidToastVariant, type ToastVariant } from "../lib/toast/variants"

const toastVariants = cva(
  "app-toast group pointer-events-auto relative flex w-full items-center justify-between gap-3 overflow-hidden border p-4 pr-8 rounded-[var(--radius-xs)] transition-all data-[swipe=cancel]:translate-x-0 data-[swipe=end]:translate-x-[var(--kb-toast-swipe-end-x)] data-[swipe=move]:translate-x-[var(--kb-toast-swipe-move-x)] data-[swipe=move]:transition-none data-[opened]:animate-in data-[closed]:animate-out data-[swipe=end]:animate-out data-[closed]:fade-out-80 data-[closed]:slide-out-to-right-full data-[opened]:slide-in-from-top-full data-[opened]:sm:slide-in-from-bottom-full",
  {
    variants: {
      variant: {
        default: "default app-toast-default",
        destructive: "destructive app-toast-error",
        success: "success app-toast-success",
        warning: "warning app-toast-warning",
        error: "error app-toast-error",
        info: "info app-toast-info"
      }
    },
    defaultVariants: {
      variant: "default"
    }
  }
)

let toastRegionOwner: symbol | null = null

type ToastListProps<T extends ValidComponent = "ol"> = ToastPrimitive.ToastListProps<T> & {
  class?: string | undefined
}

const Toaster = <T extends ValidComponent = "ol">(
  props: PolymorphicProps<T, ToastListProps<T>>
) => {
  const [local, others] = splitProps(props as ToastListProps, ["class"])
  const ownerId = Symbol("toast-region")
  const [isOwner, setIsOwner] = createSignal(false)

  onMount(() => {
    if (toastRegionOwner === null) {
      toastRegionOwner = ownerId
      setIsOwner(true)
    }
  })

  onCleanup(() => {
    if (toastRegionOwner === ownerId) {
      toastRegionOwner = null
    }
  })

  return (
    <Show when={isOwner()}>
      <Portal>
        <ToastPrimitive.Region>
          <ToastPrimitive.List
            class={cn(
              "app-toast-layer fixed top-0 flex max-h-screen w-full flex-col-reverse gap-2 p-4 sm:bottom-0 sm:right-0 sm:top-auto sm:flex-col md:max-w-[420px]",
              local.class
            )}
            {...others}
          />
        </ToastPrimitive.Region>
      </Portal>
    </Show>
  )
}

type ToastRootProps<T extends ValidComponent = "li"> = ToastPrimitive.ToastRootProps<T> &
  VariantProps<typeof toastVariants> & { class?: string | undefined }

const Toast = <T extends ValidComponent = "li">(props: PolymorphicProps<T, ToastRootProps<T>>) => {
  const [local, others] = splitProps(props as ToastRootProps, ["class", "variant"])
  return (
    <ToastPrimitive.Root
      class={cn(toastVariants({ variant: local.variant }), local.class)}
      {...others}
    />
  )
}

type ToastCloseButtonProps<T extends ValidComponent = "button"> =
  ToastPrimitive.ToastCloseButtonProps<T> & { class?: string | undefined }

const ToastClose = <T extends ValidComponent = "button">(
  props: PolymorphicProps<T, ToastCloseButtonProps<T>>
) => {
  const [local, others] = splitProps(props as ToastCloseButtonProps, ["class"])
  return (
    <ToastPrimitive.CloseButton
      class={cn(
        "absolute right-2 top-2 p-1 rounded-none shadow-none text-foreground/50 opacity-100 sm:opacity-0 transition-opacity focus:opacity-100 focus:outline-none focus:ring-2 group-hover:opacity-100",
        local.class
      )}
      {...others}
    >
      <svg
        xmlns="http://www.w3.org/2000/svg"
        viewBox="0 0 24 24"
        fill="none"
        stroke="currentColor"
        stroke-width="2"
        stroke-linecap="round"
        stroke-linejoin="round"
        class="size-4"
      >
        <path d="M18 6l-12 12" />
        <path d="M6 6l12 12" />
      </svg>
    </ToastPrimitive.CloseButton>
  )
}

type ToastTitleProps<T extends ValidComponent = "div"> = ToastPrimitive.ToastTitleProps<T> & {
  class?: string | undefined
}

const ToastTitle = <T extends ValidComponent = "div">(
  props: PolymorphicProps<T, ToastTitleProps<T>>
) => {
  const [local, others] = splitProps(props as ToastTitleProps, ["class"])
  return <ToastPrimitive.Title class={cn("text-base font-semibold", local.class)} {...others} />
}

type ToastDescriptionProps<T extends ValidComponent = "div"> =
  ToastPrimitive.ToastDescriptionProps<T> & { class?: string | undefined }

const ToastDescription = <T extends ValidComponent = "div">(
  props: PolymorphicProps<T, ToastDescriptionProps<T>>
) => {
  const [local, others] = splitProps(props as ToastDescriptionProps, ["class"])
  return <ToastPrimitive.Description class={cn("text-base opacity-90", local.class)} {...others} />
}

function ToastStatusIcon(props: { variant: VariantProps<typeof toastVariants>["variant"] }) {
  const path = () => {
    switch (props.variant) {
      case "success":
        return "M5 13l4 4L19 7"
      case "error":
      case "destructive":
        return "M12 9v4m0 4h.01M10.29 3.86L1.82 18a2 2 0 001.71 3h16.94a2 2 0 001.71-3L13.71 3.86a2 2 0 00-3.42 0z"
      case "warning":
        return "M12 9v4m0 4h.01M12 3a9 9 0 110 18 9 9 0 010-18z"
      default:
        return "M12 8h.01M11 12h1v4h1M12 3a9 9 0 110 18 9 9 0 010-18z"
    }
  }

  return (
    <svg
      xmlns="http://www.w3.org/2000/svg"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      stroke-width="2"
      stroke-linecap="round"
      stroke-linejoin="round"
      class="toast-icon size-4 shrink-0"
      aria-hidden="true"
    >
      <path d={path()} />
    </svg>
  )
}

function showToast(props: {
  title?: JSX.Element
  description?: JSX.Element
  variant?: ToastVariant
  duration?: number
}) {
  const variant = toSolidToastVariant(props.variant)
  ToastPrimitive.toaster.show((data) => (
    <Toast toastId={data.toastId} variant={variant} duration={props.duration}>
      <div class="flex items-start gap-2.5">
        <ToastStatusIcon variant={variant} />
        <div class="app-toast-body grid gap-1">
          {props.title && <ToastTitle>{props.title}</ToastTitle>}
          {props.description && <ToastDescription>{props.description}</ToastDescription>}
        </div>
      </div>
      <ToastClose />
    </Toast>
  ))
}

export { Toaster, showToast }
