import { A } from '@solidjs/router';
import { Header, Footer } from '@/components/layout';
import { LEGAL_CONTACT_EMAIL, LEGAL_EFFECTIVE_DATE } from './constants';

function Terms() {
  return (
    <>
      <Header />
      <main class="mcp-flat mx-auto max-w-[56rem] px-4 py-8 md:px-6">
        <div class="legal-container">
          <header class="legal-header">
            <h1 class="legal-title">Terms of Service</h1>
            <p class="legal-meta">Effective date: {LEGAL_EFFECTIVE_DATE}</p>
          </header>

          <article class="legal-body">
            <section class="legal-section">
              <h2 class="legal-heading">1. Acceptance of Terms</h2>
              <p class="legal-text">
                Welcome to Local Pulse. By accessing or using our event discovery platform
                and related services (the "Service"), you agree to be bound by these Terms
                of Service ("Terms"). If you do not agree to these Terms, please do not
                use the Service.
              </p>
              <p class="legal-text">
                We may modify these Terms at any time. Your continued use of the Service
                after changes constitutes acceptance of the modified Terms.
              </p>
            </section>

            <section class="legal-section">
              <h2 class="legal-heading">2. Description of Service</h2>
              <p class="legal-text">
                Local Pulse is a platform that helps users discover local events through
                poster-based event information. Our Service includes:
              </p>
              <ul class="legal-list">
                <li>Browsing and searching for events by location, type, and genre</li>
                <li>Viewing detailed event information extracted from posters</li>
                <li>Saving and organizing favorite events</li>
                <li>Uploading event posters for processing</li>
                <li>Creating and managing user accounts</li>
              </ul>
            </section>

            <section class="legal-section">
              <h2 class="legal-heading">3. User Accounts</h2>

              <h3 class="legal-subheading">Account Registration</h3>
              <p class="legal-text">
                To access certain features, you must create an account. You may register
                using your email address or through third-party authentication providers
                (Google, Spotify, Apple). You agree to provide accurate information and
                keep your account credentials secure.
              </p>

              <h3 class="legal-subheading">Account Responsibility</h3>
              <p class="legal-text">
                You are responsible for all activities that occur under your account.
                Notify us immediately of any unauthorized use. We reserve the right to
                suspend or terminate accounts that violate these Terms.
              </p>

              <h3 class="legal-subheading">Age Requirements</h3>
              <p class="legal-text">
                You must be at least 16 years old to use the Service. By using Local Pulse,
                you represent that you meet this age requirement. If you are under 18, you
                confirm that you have obtained consent from your parent or legal guardian.
              </p>
            </section>

            <section class="legal-section">
              <h2 class="legal-heading">4. User Content</h2>

              <h3 class="legal-subheading">Content You Upload</h3>
              <p class="legal-text">
                You may upload event posters and other content to the Service ("User Content").
                You retain ownership of your User Content but grant us a worldwide,
                non-exclusive, royalty-free license to use, display, reproduce, and
                distribute your User Content in connection with the Service.
              </p>

              <h3 class="legal-subheading">Content Rights Warranty</h3>
              <p class="legal-text">
                By uploading content to Local Pulse, you represent and warrant that:
              </p>
              <ul class="legal-list">
                <li>
                  You are the creator or rights holder of the content, <strong>OR</strong>
                </li>
                <li>
                  You have obtained all necessary permissions, licenses, or consents from
                  the rights holder(s) to upload and share the content on this platform, <strong>OR</strong>
                </li>
                <li>
                  The content is promotional material for a public event and you reasonably
                  believe the rights holder intends for it to be shared for event promotion purposes
                </li>
              </ul>
              <p class="legal-text">
                You acknowledge that event posters may contain copyrighted elements including
                artwork, photographs, logos, and designs owned by third parties. If you are
                not the rights holder, you accept full responsibility for ensuring you have
                the right to upload and share such content.
              </p>

              <h3 class="legal-subheading">Content Standards</h3>
              <p class="legal-text">You agree not to upload content that:</p>
              <ul class="legal-list">
                <li>Infringes intellectual property rights of others</li>
                <li>Is fraudulent, misleading, or deceptive</li>
                <li>Is unlawful, harmful, threatening, or harassing</li>
                <li>Contains malware, viruses, or malicious code</li>
                <li>Violates any applicable law or regulation</li>
                <li>Promotes illegal activities or events</li>
              </ul>

              <h3 class="legal-subheading">Content Removal</h3>
              <p class="legal-text">
                We reserve the right to remove any User Content that violates these Terms
                or that we deem inappropriate, without prior notice. If you are a rights
                holder and believe your content has been uploaded without authorization,
                please see our Copyright and Takedown Requests section below.
              </p>
            </section>

            <section class="legal-section">
              <h2 class="legal-heading">5. Acceptable Use</h2>
              <p class="legal-text">You agree not to:</p>
              <ul class="legal-list">
                <li>Use the Service for any illegal purpose</li>
                <li>Attempt to gain unauthorized access to our systems</li>
                <li>Interfere with or disrupt the Service or servers</li>
                <li>Use automated means to access the Service without permission</li>
                <li>Impersonate any person or entity</li>
                <li>Harvest or collect user information without consent</li>
                <li>Use the Service to send spam or unsolicited communications</li>
                <li>Circumvent any access controls or usage limits</li>
              </ul>
            </section>

            <section class="legal-section">
              <h2 class="legal-heading">6. Intellectual Property</h2>

              <h3 class="legal-subheading">Our Content</h3>
              <p class="legal-text">
                The Service, including its design, features, and content (excluding User
                Content), is owned by Local Pulse and protected by copyright, trademark,
                and other intellectual property laws. You may not copy, modify, distribute,
                or create derivative works without our express permission.
              </p>

              <h3 class="legal-subheading">Event Information</h3>
              <p class="legal-text">
                Event information displayed on the Service is extracted from user-uploaded
                posters and publicly available sources. We do not claim ownership of event
                information and make no guarantees about its accuracy or completeness.
              </p>

              <h3 class="legal-subheading">Copyright and Takedown Requests</h3>
              <p class="legal-text">
                If you believe content on the Service infringes your copyright or other
                intellectual property rights, please submit a notice to{' '}
                <a href={`mailto:${LEGAL_CONTACT_EMAIL}`} class="legal-link">contact us</a> containing:
              </p>
              <ul class="legal-list">
                <li>Identification of the copyrighted work claimed to be infringed</li>
                <li>Identification of the infringing material and its location on the Service</li>
                <li>Your contact information (name, address, email, phone number)</li>
                <li>A statement that you have a good faith belief the use is not authorized</li>
                <li>A statement, under penalty of perjury, that the information is accurate and you are the rights holder or authorized to act on their behalf</li>
              </ul>
              <p class="legal-text">
                We process takedown requests in accordance with applicable EU and Dutch law,
                including the EU Copyright Directive (2019/790) and Dutch Copyright Act (Auteurswet).
                We will respond to valid notices within a reasonable timeframe and inform you of
                the outcome. You may appeal content removal decisions by contacting us.
              </p>
            </section>

            <section class="legal-section">
              <h2 class="legal-heading">7. Third-Party Services</h2>
              <p class="legal-text">
                The Service may contain links to third-party websites or integrate with
                third-party services (such as authentication providers, ticket vendors,
                or venue websites). We are not responsible for the content, privacy
                practices, or availability of these third-party services.
              </p>
            </section>

            <section class="legal-section">
              <h2 class="legal-heading">8. Disclaimers</h2>

              <h3 class="legal-subheading">Service Availability</h3>
              <p class="legal-text">
                The Service is provided "as is" and "as available" without warranties
                of any kind, express or implied. We do not guarantee that the Service
                will be uninterrupted, secure, or error-free.
              </p>

              <h3 class="legal-subheading">Event Information Accuracy</h3>
              <p class="legal-text">
                We strive to provide accurate event information but cannot guarantee its
                correctness. Event details (dates, times, locations, pricing) may change
                without notice. Always verify event information with official sources
                before making plans.
              </p>

              <h3 class="legal-subheading">No Ticket Sales</h3>
              <p class="legal-text">
                Local Pulse does not sell tickets or process transactions for events.
                Any ticket purchases are made through third-party vendors, and we are
                not responsible for those transactions.
              </p>

              <h3 class="legal-subheading">User-Generated Content</h3>
              <p class="legal-text">
                Event posters and other content on Local Pulse are uploaded by users, not
                created by us. We act as a hosting provider under the EU Digital Services Act
                and do not pre-screen all uploads. We make no representations or warranties
                regarding the ownership, accuracy, or legality of user-uploaded content.
              </p>
              <p class="legal-text">
                If you are a rights holder and believe your copyrighted work appears on
                our Service without authorization, please submit a takedown request as
                described in Section 6. We will respond promptly to valid notices.
              </p>
            </section>

            <section class="legal-section">
              <h2 class="legal-heading">9. Limitation of Liability</h2>
              <p class="legal-text">
                To the maximum extent permitted by law, Local Pulse and its affiliates,
                officers, employees, and agents shall not be liable for any indirect,
                incidental, special, consequential, or punitive damages arising from
                your use of the Service, including but not limited to:
              </p>
              <ul class="legal-list">
                <li>Loss of data, profits, or business opportunities</li>
                <li>Reliance on event information that proves inaccurate</li>
                <li>Events being cancelled, rescheduled, or changed</li>
                <li>Issues with third-party services or ticket vendors</li>
                <li>Unauthorized access to your account</li>
                <li>Claims related to content uploaded by other users</li>
                <li>Intellectual property disputes arising from user-uploaded content</li>
              </ul>
            </section>

            <section class="legal-section">
              <h2 class="legal-heading">10. Indemnification</h2>
              <p class="legal-text">
                You agree to indemnify, defend, and hold harmless Local Pulse and its
                affiliates, officers, employees, and agents from any claims, damages,
                losses, liabilities, or expenses (including reasonable legal fees) arising from:
              </p>
              <ul class="legal-list">
                <li>Your use of the Service</li>
                <li>Your violation of these Terms</li>
                <li>Your User Content, including any claim that your User Content infringes
                    or violates the intellectual property rights, privacy rights, or other
                    rights of any third party</li>
                <li>Any claim by a rights holder that content you uploaded was used without
                    proper authorization</li>
              </ul>
              <p class="legal-text">
                This indemnification obligation will survive the termination of your account
                and these Terms. We reserve the right to assume exclusive defense of any
                claim subject to indemnification, in which case you agree to cooperate with
                us in asserting any available defenses.
              </p>
            </section>

            <section class="legal-section">
              <h2 class="legal-heading">11. Termination</h2>
              <p class="legal-text">
                You may stop using the Service at any time. We may suspend or terminate
                your access to the Service at our discretion, without notice, for conduct
                that we believe violates these Terms or is harmful to other users or
                third parties.
              </p>
              <p class="legal-text">
                Upon termination, your right to use the Service ceases immediately.
                Provisions of these Terms that by their nature should survive termination
                shall survive (including intellectual property, disclaimers, and limitations
                of liability).
              </p>
            </section>

            <section class="legal-section">
              <h2 class="legal-heading">12. EU Consumer Rights</h2>
              <p class="legal-text">
                If you are a consumer in the European Union, you have the right to withdraw
                from this contract within 14 days without giving any reason. The withdrawal
                period expires 14 days from the day you create your account.
              </p>
              <p class="legal-text">
                To exercise your right of withdrawal, you must inform us of your decision
                by a clear statement (e.g., email to{' '}
                <a href={`mailto:${LEGAL_CONTACT_EMAIL}`} class="legal-link">contact us</a>).
                You may use the following model withdrawal form, but it is not obligatory:
              </p>
              <p class="legal-text" style={{ "font-style": "italic", "padding-left": "1rem", "border-left": "2px solid var(--color-border)" }}>
                "I hereby give notice that I withdraw from my contract for the provision
                of the Local Pulse service. Account created on: [DATE]. Name: [YOUR NAME].
                Email: [YOUR EMAIL]. Date: [TODAY'S DATE]."
              </p>
              <p class="legal-text">
                <strong>Important:</strong> By using the Service before the withdrawal period
                expires, you acknowledge that you may lose your right of withdrawal once the
                Service has been fully performed.
              </p>
            </section>

            <section class="legal-section">
              <h2 class="legal-heading">13. Content Moderation (Digital Services Act)</h2>
              <p class="legal-text">
                In accordance with the EU Digital Services Act (Regulation 2022/2065), we
                maintain the following content moderation practices:
              </p>
              <ul class="legal-list">
                <li>
                  <strong>Content Review:</strong> User-uploaded posters are reviewed through
                  automated systems and human moderation to detect prohibited content.
                </li>
                <li>
                  <strong>Notice and Action:</strong> If you believe content violates our Terms
                  or applicable law, you can report it through our platform or by emailing{' '}
                  <a href={`mailto:${LEGAL_CONTACT_EMAIL}`} class="legal-link">contact us</a>.
                </li>
                <li>
                  <strong>Decisions and Appeals:</strong> When we remove or restrict content, we
                  will notify you of the reasons. You have the right to appeal content moderation
                  decisions within 6 months by contacting us.
                </li>
                <li>
                  <strong>Transparency:</strong> We publish information about our content moderation
                  activities as required by the DSA.
                </li>
              </ul>
              <p class="legal-text">
                We do not use automated decision-making that significantly affects users without
                human oversight.
              </p>
            </section>

            <section class="legal-section">
              <h2 class="legal-heading">14. Governing Law</h2>
              <p class="legal-text">
                These Terms shall be governed by and construed in accordance with the
                laws of the Netherlands, without regard to conflict of law principles.
                Applicable EU regulations, including the General Data Protection Regulation
                (GDPR) and the Digital Services Act (DSA), apply in full.
              </p>
              <p class="legal-text">
                If you are a consumer residing in the European Union, you will benefit
                from any mandatory provisions of the law of your country of residence.
                Nothing in these Terms affects your rights as a consumer to rely on such
                mandatory provisions.
              </p>
            </section>

            <section class="legal-section">
              <h2 class="legal-heading">15. Dispute Resolution</h2>
              <p class="legal-text">
                Any disputes arising from these Terms or your use of the Service shall
                first be attempted to be resolved through good-faith negotiation. Please
                contact us at <a href={`mailto:${LEGAL_CONTACT_EMAIL}`} class="legal-link">contact us</a> to
                discuss any concerns.
              </p>
              <p class="legal-text">
                <strong>EU Online Dispute Resolution:</strong> The European Commission provides
                an Online Dispute Resolution (ODR) platform for consumers in the EU. You can
                access it at{' '}
                <a href="https://ec.europa.eu/consumers/odr" class="legal-link" target="_blank" rel="noopener noreferrer">
                  https://ec.europa.eu/consumers/odr
                </a>.
              </p>
              <p class="legal-text">
                <strong>Court Jurisdiction:</strong> If you are a consumer in the European Union,
                you may bring proceedings in the courts of your country of residence. For all
                other disputes, the courts of Amsterdam, the Netherlands, shall have exclusive
                jurisdiction.
              </p>
            </section>

            <section class="legal-section">
              <h2 class="legal-heading">16. Our Commitment to Fairness</h2>
              <p class="legal-text">
                Local Pulse is built on a principle of equal opportunity for all events.
                We do not offer promoted listings, paid visibility boosts, or advertising
                that allows well-funded event organizers to overshadow smaller ones.
              </p>
              <p class="legal-text">
                Every event uploaded to Local Pulse receives the same treatment in our
                discovery algorithms, regardless of the organizer's budget or resources.
                We believe event discovery should be based on relevance and user interest,
                not on who can pay the most.
              </p>
              <p class="legal-text">
                This service is currently free. To sustain this fair model without
                introducing pay-for-visibility features, we may in the future ask users
                to voluntarily support the platform. Any future changes to this model
                will be communicated clearly and will not compromise our commitment to
                equal treatment of all events.
              </p>
            </section>

            <section class="legal-section">
              <h2 class="legal-heading">17. General Provisions</h2>
              <ul class="legal-list">
                <li>
                  <strong>Entire Agreement:</strong> These Terms, together with our{' '}
                  <A href="/privacy" class="legal-link">Privacy Policy</A>, constitute
                  the entire agreement between you and Local Pulse.
                </li>
                <li>
                  <strong>Severability:</strong> If any provision of these Terms is found
                  unenforceable, the remaining provisions shall continue in effect.
                </li>
                <li>
                  <strong>Waiver:</strong> Our failure to enforce any right or provision
                  shall not constitute a waiver of that right or provision.
                </li>
                <li>
                  <strong>Assignment:</strong> You may not assign your rights under these
                  Terms without our consent. We may assign our rights without restriction.
                </li>
              </ul>
            </section>

            <section class="legal-section">
              <h2 class="legal-heading">18. Contact Us</h2>
              <p class="legal-text">
                If you have questions about these Terms of Service, please contact us at:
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

export default Terms;
