import unittest
from devos.council.pipeline import render_documents


class CouncilValidationTests(unittest.TestCase):
    def test_missing_acceptance_and_cycle_are_rejected(self):
        spec=dict(goal='Example',requirements=[dict(description='Do work',acceptance=[])],
            components=[dict(name='A',purpose='Work',files=['a.py'],depends_on=[])],
            technical_approach='A detailed technical approach.',design='A detailed design for the application.')
        with self.assertRaisesRegex(ValueError,'acceptance'):
            render_documents(spec,[])
        spec['requirements'][0]['acceptance']=['Works']
        spec['components'][0]['depends_on']=['A']
        with self.assertRaisesRegex(ValueError,'cycle'):
            render_documents(spec,[])

    def test_ids_and_minutes_are_deterministic_projections(self):
        spec=dict(goal='Example',requirements=[dict(description='Do work',acceptance=['Works'])],
            components=[dict(name='A',purpose='Work',files=['a.py'],depends_on=[])],
            technical_approach='A detailed technical approach.',design='A detailed design for the application.')
        docs=render_documents(spec,[dict(speaker='D1',text='Actual contribution')])
        self.assertIn('FR-001',docs['PRD.md'])
        self.assertIn('AC-001',docs['PRD.md'])
        self.assertIn('Actual contribution',docs['minutes.md'])
        self.assertIn('flowchart',docs['Design.md'])
