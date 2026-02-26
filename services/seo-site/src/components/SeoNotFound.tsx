import { Title } from "@solidjs/meta";
import { HttpStatusCode } from "@solidjs/start";

export default function SeoNotFound() {
  return (
    <main class="seo-empty">
      <Title>Event Not Found | Local Pulse</Title>
      <HttpStatusCode code={404} />
      <h1>Event not found</h1>
      <p>The requested event page does not exist or is no longer available.</p>
      <a class="seo-link" href="/">
        Back to Local Pulse
      </a>
    </main>
  );
}
