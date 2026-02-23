import { A } from '@solidjs/router';
import { Header, Footer } from '@/components/layout';
import { LEGAL_CONTACT_EMAIL, LEGAL_EFFECTIVE_DATE } from './constants';

function Privacy() {
  return (
    <>
      <Header />
      <main class="mcp-flat mx-auto max-w-[56rem] px-4 py-8 md:px-6">
        <div class="legal-container">
          <header class="legal-header">
            <h1 class="legal-title">Privacy Policy</h1>
            <p class="legal-meta">Effective date: {LEGAL_EFFECTIVE_DATE}</p>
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
              <h2 class="legal-heading">2. Data Controller</h2>
              <p class="legal-text">
                For the purposes of the General Data Protection Regulation (GDPR) and Dutch
                data protection law (Uitvoeringswet AVG), the data controller responsible
                for your personal data is:
              </p>
              <p class="legal-text">
                <strong>Local Pulse</strong><br />
                The Netherlands<br />
                Email: <a href={`mailto:${LEGAL_CONTACT_EMAIL}`} class="legal-link">contact us</a>
              </p>
              <p class="legal-text">
                If you have any questions about how we process your data, please contact us
                at the email address above.
              </p>
            </section>

            <section class="legal-section">
              <h2 class="legal-heading">3. Information We Collect</h2>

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

            </section>

            <section class="legal-section">
              <h2 class="legal-heading">4. How We Use Your Information (Legal Basis)</h2>
              <p class="legal-text">
                Under the GDPR, we must have a legal basis to process your personal data.
                Below we explain how we use your information and the legal basis for each purpose:
              </p>

              <h3 class="legal-subheading">Contract Performance (Article 6(1)(b) GDPR)</h3>
              <ul class="legal-list">
                <li>Provide, maintain, and improve the Service</li>
                <li>Process your account registration and authentication</li>
                <li>Respond to your inquiries and support requests</li>
              </ul>

              <h3 class="legal-subheading">Legitimate Interests (Article 6(1)(f) GDPR)</h3>
              <ul class="legal-list">
                <li>Personalize your experience and show relevant events</li>
                <li>Detect, prevent, and address technical issues or fraud</li>
                <li>Improve our platform based on usage patterns</li>
              </ul>
              <p class="legal-text">
                Our legitimate interests include operating and improving our Service,
                protecting against fraud, and ensuring security. We balance these interests
                against your rights and freedoms.
              </p>

              <h3 class="legal-subheading">Consent (Article 6(1)(a) GDPR)</h3>
              <ul class="legal-list">
                <li>Send you marketing communications (if you opt in)</li>
                <li>Use analytics cookies to understand visitor behavior</li>
              </ul>

              <h3 class="legal-subheading">Legal Obligation (Article 6(1)(c) GDPR)</h3>
              <ul class="legal-list">
                <li>Comply with applicable laws and regulations</li>
                <li>Respond to lawful requests from authorities</li>
              </ul>
            </section>

            <section class="legal-section">
              <h2 class="legal-heading">5. Information Sharing</h2>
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
              <h2 class="legal-heading">6. Data Retention</h2>
              <p class="legal-text">
                We retain your personal information only for as long as necessary to fulfill
                the purposes for which it was collected. Specific retention periods:
              </p>
              <ul class="legal-list">
                <li>
                  <strong>Account data:</strong> Retained while your account is active.
                  You may request deletion at any time.
                </li>
                <li>
                  <strong>Uploaded posters:</strong> Retained while the event is relevant.
                  Posters for past events are periodically removed along with associated
                  images from our storage.
                </li>
                <li>
                  <strong>Enrichment cache:</strong> Cached venue and artist data expires
                  after 30 days and is refreshed as needed.
                </li>
                <li>
                  <strong>Analytics/telemetry data:</strong> Search and product telemetry
                  can be deleted upon request using your anonymous identifier. Consent
                  preferences are stored for 180 days.
                </li>
                <li>
                  <strong>Draft posters:</strong> Temporary upload URLs expire after 15 minutes.
                  Drafts are deleted when you publish or manually remove them.
                </li>
              </ul>
              <p class="legal-text">
                You may request deletion of your account and associated data at any time
                by contacting us at <a href={`mailto:${LEGAL_CONTACT_EMAIL}`} class="legal-link">contact us</a>.
                We will process your request within 30 days.
              </p>
            </section>

            <section class="legal-section">
              <h2 class="legal-heading">7. Your Rights (GDPR)</h2>
              <p class="legal-text">
                Under the GDPR, you have the following rights regarding your personal data:
              </p>
              <ul class="legal-list">
                <li><strong>Right of access:</strong> Request a copy of the personal data we hold about you</li>
                <li><strong>Right to rectification:</strong> Correct inaccurate or incomplete information</li>
                <li><strong>Right to erasure:</strong> Request deletion of your personal data ("right to be forgotten")</li>
                <li><strong>Right to restrict processing:</strong> Limit how we use your data in certain circumstances</li>
                <li><strong>Right to data portability:</strong> Receive your data in a structured, machine-readable format</li>
                <li><strong>Right to object:</strong> Object to processing based on legitimate interests or for marketing</li>
                <li><strong>Right to withdraw consent:</strong> Where processing is based on consent, you may withdraw at any time</li>
              </ul>
              <p class="legal-text">
                To exercise these rights, please contact us at{' '}
                <a href={`mailto:${LEGAL_CONTACT_EMAIL}`} class="legal-link">contact us</a>.
                We will respond to your request within 30 days.
              </p>
              <p class="legal-text">
                <strong>Right to complain:</strong> If you believe we have not handled your data correctly,
                you have the right to lodge a complaint with the Dutch Data Protection Authority
                (Autoriteit Persoonsgegevens):
              </p>
              <p class="legal-text">
                <strong>Autoriteit Persoonsgegevens</strong><br />
                Website:{' '}
                <a href="https://autoriteitpersoonsgegevens.nl" class="legal-link" target="_blank" rel="noopener noreferrer">
                  autoriteitpersoonsgegevens.nl
                </a><br />
                Phone: +31 (0)88 - 180 52 50
              </p>
            </section>

            <section class="legal-section">
              <h2 class="legal-heading">8. Cookies and Tracking</h2>
              <p class="legal-text">
                We use cookies and similar tracking technologies to collect and store
                information. In accordance with EU cookie law (ePrivacy Directive) and
                GDPR, we request your consent before placing non-essential cookies.
              </p>
              <ul class="legal-list">
                <li>
                  <strong>Strictly Necessary Cookies:</strong> Required for core site functionality
                  (authentication, security, preferences). These are placed without consent as
                  they are essential to provide the Service.
                </li>
                <li>
                  <strong>Analytics Cookies:</strong> Help us understand how visitors interact
                  with our Service. These are only placed after you give explicit consent via
                  our cookie banner. You can withdraw consent at any time.
                </li>
              </ul>
              <p class="legal-text">
                You can manage your cookie preferences at any time through our Privacy
                Settings accessible from the footer of any page, or by adjusting your
                browser settings. Note that disabling essential cookies may affect site functionality.
              </p>
            </section>

            <section class="legal-section">
              <h2 class="legal-heading">9. Security</h2>
              <p class="legal-text">
                We implement appropriate technical and organizational measures to protect
                your personal information against unauthorized access, alteration, disclosure,
                or destruction. However, no method of transmission over the Internet or
                electronic storage is 100% secure.
              </p>
            </section>

            <section class="legal-section">
              <h2 class="legal-heading">10. Children's Privacy</h2>
              <p class="legal-text">
                Our Service is not intended for children under 16 years of age, in accordance
                with Dutch implementation of the GDPR. We do not knowingly collect personal
                information from children under 16. If you believe we have collected information
                from a child under 16, please contact us immediately at{' '}
                <a href={`mailto:${LEGAL_CONTACT_EMAIL}`} class="legal-link">contact us</a> and
                we will delete the data.
              </p>
            </section>

            <section class="legal-section">
              <h2 class="legal-heading">11. International Data Transfers</h2>
              <p class="legal-text">
                Your personal data is primarily processed within the European Economic Area (EEA).
                However, some of our service providers may process data outside the EEA
                (e.g., cloud infrastructure, authentication providers).
              </p>
              <p class="legal-text">
                When we transfer data outside the EEA, we ensure appropriate safeguards are in place:
              </p>
              <ul class="legal-list">
                <li>
                  <strong>Adequacy decisions:</strong> Transfers to countries the European Commission
                  has determined provide adequate data protection (e.g., under the EU-US Data Privacy Framework).
                </li>
                <li>
                  <strong>Standard Contractual Clauses (SCCs):</strong> EU-approved contractual terms
                  that require recipients to protect your data to European standards.
                </li>
              </ul>
              <p class="legal-text">
                You may request a copy of the safeguards we use by contacting us at{' '}
                <a href={`mailto:${LEGAL_CONTACT_EMAIL}`} class="legal-link">contact us</a>.
              </p>
            </section>

            <section class="legal-section">
              <h2 class="legal-heading">12. Changes to This Policy</h2>
              <p class="legal-text">
                We may update this Privacy Policy from time to time. We will notify you
                of any material changes by posting the new policy on this page and updating
                the "Effective date" above. Your continued use of the Service after changes
                constitutes acceptance of the updated policy.
              </p>
            </section>

            <section class="legal-section">
              <h2 class="legal-heading">13. Contact Us</h2>
              <p class="legal-text">
                If you have questions about this Privacy Policy or our privacy practices,
                please contact us at:
              </p>
              <p class="legal-text">
                <a href={`mailto:${LEGAL_CONTACT_EMAIL}`} class="legal-link">contact us</a>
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
