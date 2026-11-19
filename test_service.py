import unittest
from service import predict

class ForecastTests(unittest.TestCase):
    def test_model_uses_features_and_rejects_duplicate_ids(self):
        model = {'bias': {'regular': 0.0, 'critical': 8.0}}
        self.assertEqual(predict(model, [{'id':'a','cohort':'regular','lastValue':10}]), [{'id':'a','cohort':'regular','value':10.0}])
        with self.assertRaises(ValueError):
            predict(model, [{'id':'a','cohort':'regular','lastValue':10}]*2)
        with self.assertRaises(ValueError):
            predict(model, [{'id':'a','cohort':'regular','lastValue':float('nan')}])

if __name__ == '__main__':
    unittest.main()
