import { A } from '@solidjs/router';
import { Header, Footer } from '@/components/layout';

const EFFECTIVE_DATE = 'January 2, 2026';
const CONTACT_EMAIL = 'privacy@localpulse.app';

function Privacy() {
  return (
    <>
      <Header />
      <main class="legal-page">
        <div class="legal-container">
          <header class="legal-header">
            <h1 class="legal-title">Privacy Policy</h1>
            <p class="legal-meta">Effective date: {EFFECTIVE_DATE}</p>
          </header>

          <article class="legal-body">
            <section class="legal-section">
              <h2 class="legal-heading">1. Introduction</h2>
              <p class="legal-text">
                Local Pulse ("we," "our," or "us") is committed to protecting your privacy.
                This Privacy Policy explains how we collect, use, disclose, and safeguard
                your information when you use our event discovery platform and related services
                (collectively, the "Service").
              </p>
              <p class="legal-text">
                By using Local Pulse, you agree to the collection and use of information
                in accordance with this policy. If you do not agree with our policies,
                please do not use our Service.
              </p>
            </section>

            <section class="legal-section">
              <h2 class="legal-heading">2. Information We Collect</h2>

              <h3 class="legal-subheading">Information You Provide</h3>
              <ul class="legal-list">
                <li>
                  <strong>Account Information:</strong> When you create an account, we collect
                  your email address and any profile information you choose to provide
                  (display name, profile photo).
                </li>
                <li>
                  <strong>Authentication Data:</strong> If you sign in using Google, Spotify,
                  or Apple, we receive basic profile information from these providers as
                  authorized by you.
                </li>
                <li>
                  <strong>User Content:</strong> Event posters you upload, saved events,
                  and any feedback or communications you send us.
                </li>
              </ul>

              <h3 class="legal-subheading">Information Collected Automatically</h3>
              <ul class="legal-list">
                <li>
                  <strong>Usage Data:</strong> How you interact with our Service, including
                  pages viewed, search queries, events browsed, and features used.
                </li>
                <li>
                  <strong>Device Information:</strong> Browser type, operating system,
                  device identifiers, and general location derived from IP address.
                </li>
                <li>
                  <strong>Cookies and Similar Technologies:</strong> We use essential cookies
                  for core functionality and optional analytics cookies with your consent.
                  See our <A href="/privacy" class="legal-link">Cookie Settings</A> for details.
                </li>
              </ul>

              <h3 class="legal-subheading">Location Information</h3>
              <p class="legal-text">
                With your explicit consent, we may collect precise location data to show
                events near you. You can enable or disable location access at any time
                through your browser settings or our Privacy Settings.
              </p>
            </section>

            <section class="legal-section">
              <h2 class="legal-heading">3. How We Use Your Information</h2>
              <p class="legal-text">We use the information we collect to:</p>
              <ul class="legal-list">
                <li>Provide, maintain, and improve the Service</li>
                <li>Personalize your experience and show relevant events</li>
                <li>Process your account registration and authentication</li>
                <li>Send you service-related communications</li>
                <li>Respond to your inquiries and support requests</li>
                <li>Analyze usage patterns to improve our platform</li>
                <li>Detect, prevent, and address technical issues or fraud</li>
                <li>Comply with legal obligations</li>
              </ul>
            </section>

            <section class="legal-section">
              <h2 class="legal-heading">4. Information Sharing</h2>
              <p class="legal-text">
                We do not sell your personal information. We may share information in
                the following circumstances:
              </p>
              <ul class="legal-list">
                <li>
                  <strong>Service Providers:</strong> With third parties who perform services
                  on our behalf (hosting, analytics, authentication).
                </li>
                <li>
                  <strong>Legal Requirements:</strong> When required by law, legal process,
                  or to protect our rights, safety, or property.
                </li>
                <li>
                  <strong>Business Transfers:</strong> In connection with a merger, acquisition,
                  or sale of assets, with appropriate confidentiality protections.
                </li>
                <li>
                  <strong>With Your Consent:</strong> When you explicitly authorize us to
                  share information.
                </li>
              </ul>
            </section>

            <section class="legal-section">
              <h2 class="legal-heading">5. Data Retention</h2>
              <p class="legal-text">
                We retain your personal information for as long as your account is active
                or as needed to provide you services. We will retain and use your information
                as necessary to comply with legal obligations, resolve disputes, and
                enforce our agreements.
              </p>
              <p class="legal-text">
                You may request deletion of your account and associated data at any time
                by contacting us at <a href={`mailto:${CONTACT_EMAIL}`} class="legal-link">{CONTACT_EMAIL}</a>.
              </p>
            </section>

            <section class="legal-section">
              <h2 class="legal-heading">6. Your Rights and Choices</h2>
              <p class="legal-text">Depending on your location, you may have the right to:</p>
              <ul class="legal-list">
                <li>Access the personal information we hold about you</li>
                <li>Correct inaccurate or incomplete information</li>
                <li>Request deletion of your personal information</li>
                <li>Object to or restrict certain processing activities</li>
                <li>Data portability (receive your data in a structured format)</li>
                <li>Withdraw consent where processing is based on consent</li>
              </ul>
              <p class="legal-text">
                To exercise these rights, please contact us at{' '}
                <a href={`mailto:${CONTACT_EMAIL}`} class="legal-link">{CONTACT_EMAIL}</a>.
              </p>
            </section>

            <section class="legal-section">
              <h2 class="legal-heading">7. Cookies and Tracking</h2>
              <p class="legal-text">
                We use cookies and similar tracking technologies to collect and store
                information. You can manage your cookie preferences through our Privacy
                Settings accessible from the footer of any page.
              </p>
              <ul class="legal-list">
                <li>
                  <strong>Essential Cookies:</strong> Required for core site functionality.
                  Cannot be disabled.
                </li>
                <li>
                  <strong>Analytics Cookies:</strong> Help us understand how visitors
                  interact with our Service. Optional and can be disabled.
                </li>
              </ul>
            </section>

            <section class="legal-section">
              <h2 class="legal-heading">8. Security</h2>
              <p class="legal-text">
                We implement appropriate technical and organizational measures to protect
                your personal information against unauthorized access, alteration, disclosure,
                or destruction. However, no method of transmission over the Internet or
                electronic storage is 100% secure.
              </p>
            </section>

            <section class="legal-section">
              <h2 class="legal-heading">9. Children's Privacy</h2>
              <p class="legal-text">
                Our Service is not intended for children under 13 years of age. We do not
                knowingly collect personal information from children under 13. If you believe
                we have collected information from a child under 13, please contact us
                immediately.
              </p>
            </section>

            <section class="legal-section">
              <h2 class="legal-heading">10. International Data Transfers</h2>
              <p class="legal-text">
                Your information may be transferred to and processed in countries other
                than your country of residence. These countries may have different data
                protection laws. We ensure appropriate safeguards are in place for such
                transfers.
              </p>
            </section>

            <section class="legal-section">
              <h2 class="legal-heading">11. Changes to This Policy</h2>
              <p class="legal-text">
                We may update this Privacy Policy from time to time. We will notify you
                of any material changes by posting the new policy on this page and updating
                the "Effective date" above. Your continued use of the Service after changes
                constitutes acceptance of the updated policy.
              </p>
            </section>

            <section class="legal-section">
              <h2 class="legal-heading">12. Contact Us</h2>
              <p class="legal-text">
                If you have questions about this Privacy Policy or our privacy practices,
                please contact us at:
              </p>
              <p class="legal-text">
                <a href={`mailto:${CONTACT_EMAIL}`} class="legal-link">{CONTACT_EMAIL}</a>
              </p>
            </section>
          </article>
        </div>
      </main>
      <Footer />
    </>
  );
}

export default Privacy;
