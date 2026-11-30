import logging
from uuid import uuid4

from odoo import models,  fields,  api,  _
from odoo.exceptions import UserError, AccessError

_logger = logging.getLogger(__name__)

class gdpr_inventory_state(models.Model):
    _name = 'gdpr.inventory.state'
    _description = 'GDPR Inventory State'

    name = fields.Char(string='Name', required=True)
    sequence = fields.Integer(string='Sequence')
    fold = fields.Boolean()
    technical_name = fields.Char(string='Technical Name')

class gdpr_system(models.Model):
    _name = 'gdpr.system'
    _description = 'GDPR Data System'

    name = fields.Char(string='Name')
    description = fields.Text(string='Description')

class gdpr_subject(models.Model):
    _name = 'gdpr.subject'
    _description = 'GDPR Data Subject'

    name = fields.Char(string='Name')

class gdpr_data_type(models.Model):
    _name = 'gdpr.data_type'
    _description = 'GDPR Data Type'

    name = fields.Char(string='Name')

class gdpr_role(models.Model):
    _name = 'gdpr.role'
    _description = 'GDPR Role'

    name = fields.Char(string='Name')

class gdpr_category(models.Model):
    _name = 'gdpr.category'
    _description = 'GDPR Category'

    sequence = fields.Integer(string='Sequence')
    name = fields.Char(string='Name')
    description = fields.Text(string='Description')
    inventory_ids = fields.One2many(comodel_name='gdpr.inventory',inverse_name='category')

class gdpr_bp(models.Model):
    _name = 'gdpr.bp'
    _description = 'GDPR Business Process'

    sequence = fields.Integer(string='Sequence')
    name = fields.Char(string='Name')

class GdprLog(models.Model):
    _name = "gdpr.log"
    _description = "GDPR model to keep logs of restrictions"

    name = fields.Char(default=str(uuid4()))
    restriction_date = fields.Datetime(default=fields.Datetime.now())
    inventory_id = fields.Many2one(comodel_name="gdpr.inventory")
    responsible = fields.Many2one(comodel_name="res.users")
    restriction_domain = fields.Char()
    restriction_method = fields.Char()
    result = fields.Selection(
        selection=[
            ('restricted', 'Restricted'),
            ('fields_restricted', 'Fields Cleared'),
            ('skipped_hold', 'Skipped (Legal Hold)'),
            ('failed', 'Failed'),
        ],
        string='Result',
        help="restricted: the record was restricted (erased or archived). "
             "fields_restricted: the record is kept and its personal data "
             "fields were cleared — a different outcome from restricted, and "
             "not a failure. skipped_hold: the record was under legal hold and "
             "left untouched. failed: the restriction raised an error.")
    note = fields.Text(string='Note')

class gdpr_lawsection(models.Model):
    """
    1. Processing shall be lawful only if and to the extent that at least one of the following applies:
=> Article: 9
(a) the data subject has given consent to the processing of his or her personal data for one or more specific purposes;
=> Article: 7
=> Recital: 42,  171
(b) processing is necessary for the performance of a contract to which the data subject is party or in order to take steps at the request of the data subject prior to entering into a contract;
(c) processing is necessary for compliance with a legal obligation to which the controller is subject;
(d) processing is necessary in order to protect the vital interests of the data subject or of another natural person;
(e) processing is necessary for the performance of a task carried out in the public interest or in the exercise of official authority vested in the controller;
(f) processing is necessary for the purposes of the legitimate interests pursued by the controller or by a third party,  except where such interests are overridden by the interests or fundamental rights and freedoms of the data subject which require protection of personal data,  in particular where the data subject is a child.
=> Article: 13,  21
=> Recital: 113,  47
    """
    _name = 'gdpr.lawsection'
    _description = "Lawfullness of processing"

    sequence = fields.Integer(string='Sequence')
    name = fields.Char(string='Name',translate=True)
    description = fields.Html(string='Description',translate=True)
    consent = fields.Boolean(string='Consent')

    article_ref = fields.Char(
        string='Article reference',
        help="Canonical citation into the law corpus, e.g. '6.1(f)'. "
             "Resolved against gdpr.law.article, never against a website.",
    )
    law_article_id = fields.Many2one(
        comodel_name='gdpr.law.article',
        string='Law article',
        compute='_compute_law_article',
        store=True,
        readonly=False,
        help="The article this basis rests on. Filled from article_ref.",
    )
    eli_ref = fields.Char(
        string='ELI reference',
        help="European Legislation Identifier, e.g. "
             "http://data.europa.eu/eli/reg/2016/679/oj",
    )
    # national_law_ids lives in gdpr_law_se, not here.
    #
    # gdpr.law.provision is owned by gdpr_law_se, which gdpr_inventory does not
    # depend on. Declared here, Odoo degraded the comodel to the abstract
    # `_unknown` model: the field "existed", the relation table was created
    # WITHOUT a foreign key, and a warning was logged on every installation.
    # A field that is half there is worse than a field that is absent.

    @api.depends('article_ref')
    def _compute_law_article(self):
        Article = self.env['gdpr.law.article']
        for basis in self:
            basis.law_article_id = (
                Article.resolve_reference(basis.article_ref)['article']
                if basis.article_ref
                else Article
            )

    @api.constrains('article_ref')
    def _check_article_ref(self):
        """A citation that points at nothing is worse than no citation."""
        for basis in self:
            if basis.article_ref:
                self.env['gdpr.law.article'].resolve_reference(basis.article_ref)

    @api.model
    def _link_national_law(self):
        """Attach the SFS 2018:218 provisions that qualify each basis.

        Called from data XML, so it must tolerate the act not being loaded:
        gdpr_law_se may be absent, or present but not yet synced. A basis
        without a national qualifier is still valid — several of the EU
        grounds are simply not restricted by Swedish law.
        """
        try:
            Provision = self.env['gdpr.law.provision']
        except KeyError:
            # gdpr_law_se is not installed: the bases work without a national
            # qualifier, they just have none yet.
            return True
        # The field itself is declared by gdpr_law_se, so when the model is
        # absent the field is absent too — writing to it would raise. Check
        # both: a model can exist in the registry while the field was not
        # loaded (a partially updated module).
        if 'national_law_ids' not in self._fields:
            _logger.info(
                "gdpr.lawsection: gdpr.law.provision exists but "
                "national_law_ids is not declared; skipping the national link")
            return True
        mapping = {
            'gdpr_inventory.lawfullness_obligation': [(2, 1)],
            'gdpr_inventory.lawfullness_public_interest': [(2, 2)],
            'gdpr_inventory.lawfullness_consent': [(2, 4)],
        }
        for xmlid, citations in mapping.items():
            basis = self.env.ref(xmlid, raise_if_not_found=False)
            if not basis:
                continue
            provisions = Provision
            for chapter, section in citations:
                provisions |= Provision.search(
                    [('chapter', '=', chapter), ('section', '=', section)],
                    limit=1,
                )
            if provisions:
                basis.national_law_ids = [(6, 0, provisions.ids)]
        return True

class gdpr_security(models.Model):
    """

        1. Taking into account the state of the art,  the costs of implementation and the nature,  scope,  context and purposes of processing as well as the risk of varying likelihood and severity for the rights and freedoms of natural persons,  the controller and the processor shall implement appropriate technical and organisational measures to ensure a level of security appropriate to the risk,  including inter alia as appropriate:
        (a) the pseudonymisation and encryption of personal data;
        => Article: 4
        (b) the ability to ensure the ongoing confidentiality,  integrity,  availability and resilience of processing systems and services;
        (c) the ability to restore the availability and access to personal data in a timely manner in the event of a physical or technical incident;
        (d) a process for regularly testing,  assessing and evaluating the effectiveness of technical and organisational measures for ensuring the security of the processing.
        2. In assessing the appropriate level of security account shall be taken in particular of the risks that are presented by processing,  in particular from accidental or unlawful destruction,  loss,  alteration,  unauthorised disclosure of,  or access to personal data transmitted,  stored or otherwise processed.
        => Recital: 75
        3. Adherence to an approved code of conduct as referred to in Article 40 or an approved certification mechanism as referred to in Article 42 may be used as an element by which to demonstrate compliance with the requirements set out in paragraph 1 of this Article.
        4. The controller and processor shall take steps to ensure that any natural person acting under the authority of the controller or the processor who has access to personal data does not process them except on instructions from the controller,  unless he or she is required to do so by Union or Member State law.


        1. Med beaktande av den senaste utvecklingen,  genomförandekostnaderna och behandlingens art,  omfattning,  sammanhang och ändamål samt riskerna,  av varierande sannolikhetsgrad och allvar,  för fysiska personers rättigheter och friheter ska den personuppgiftsansvarige och personuppgiftsbiträdet vidta lämpliga tekniska och organisatoriska åtgärder för att säkerställa en säkerhetsnivå som är lämplig i förhållande till risken,  inbegripet,  när det är lämpligt
        a) pseudonymisering och kryptering av personuppgifter,
        => Artikel: 4
        b) förmågan att fortlöpande säkerställa konfidentialitet,  integritet,  tillgänglighet och motståndskraft hos behandlingssystemen och -tjänsterna,
        c) förmågan att återställa tillgängligheten och tillgången till personuppgifter i rimlig tid vid en fysisk eller teknisk incident,
        d) ett förfarande för att regelbundet testa,  undersöka och utvärdera effektiviteten hos de tekniska och organisatoriska åtgärder som ska säkerställa behandlingens säkerhet.
        2. Vid bedömningen av lämplig säkerhetsnivå ska särskild hänsyn tas till de risker som behandling medför,  i synnerhet från oavsiktlig eller olaglig förstöring,  förlust eller ändring eller till obehörigt röjande av eller obehörig åtkomst till de personuppgifter som överförts,  lagrats eller på annat sätt behandlats.
        => Grundläggande: 75
        3. Anslutning till en godkänd uppförandekod som avses i artikel 40 eller en godkänd certifieringsmekanism som avses i artikel 42 får användas för att visa att kraven i punkt 1 i den här artikeln följs.
        4. Den personuppgiftsansvarige och personuppgiftsbiträdet ska vidta åtgärder för att säkerställa att varje fysisk person som utför arbete under den personuppgiftsansvariges eller personuppgiftsbiträdets överinseende,  och som får tillgång till personuppgifter,  endast behandlar dessa på instruktion från den personuppgiftsansvarige,  om inte unionsrätten eller medlemsstaternas nationella rätt ålägger honom eller henne att göra det.

    """
    _name = 'gdpr.security'
    _description = "Security of processing"

    name = fields.Char()
    description = fields.Text()
