import { Title } from "@solidjs/meta";
import { HttpStatusCode } from "@solidjs/start";

export default function NotFound() {
  return (
    <main class="seo-empty">
      <Title>Not Found | Local Pulse</Title>
      <HttpStatusCode code={404} />
      <h1>Page not found</h1>
      <p>We could not find this page.</p>
      <a class="seo-link" href="/">
        Back to Local Pulse
      </a>
    </main>
  );
}
