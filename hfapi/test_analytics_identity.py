"""Private tester matching and verified-only analytics profile contracts."""
import hashlib,json,tempfile,unittest
from pathlib import Path
import analytics_identity as ai

class IdentityTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/'roster.json'
        self.phone='9000000000'
        self.path.write_text(json.dumps({'user_ids':[42],'phone_sha256':[hashlib.sha256(self.phone.encode()).hexdigest()]}))
    def test_private_roster_matches_account_and_verified_phone_only(self):
        self.assertTrue(ai.internal_user({'id':42},self.path))
        self.assertTrue(ai.internal_user({'id':43,'phone':'+91'+self.phone,'phone_verified':1},self.path))
        self.assertFalse(ai.internal_user({'id':43,'phone':self.phone,'phone_verified':0},self.path))
        self.assertFalse(ai.internal_user({'id':44,'phone':'8111111111','phone_verified':1},self.path))
    def test_missing_roster_does_not_break_owner_exclusion(self):
        self.assertTrue(ai.internal_user({'id':1},'/does-not-exist'))
        self.assertFalse(ai.internal_user({'id':999},'/does-not-exist'))
    def test_profile_uses_account_id_and_only_verified_contacts(self):
        user={'id':43,'name':'Test user','email':'fixture@example.invalid','phone':self.phone}
        p=ai.person_properties(user);self.assertEqual(p['account_id'],'u_43')
        self.assertNotIn('email',p);self.assertNotIn('phone',p)
        p=ai.person_properties(dict(user,google_verified=1,phone_verified=1),True)
        self.assertEqual(p['email'],user['email']);self.assertEqual(p['phone'],'+91'+self.phone)
        self.assertTrue(p['$internal_or_test_user'])

if __name__=='__main__':unittest.main()
