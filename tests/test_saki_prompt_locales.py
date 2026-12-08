import pytest
from flask import Flask
import app as app_module
import blueprints.chat as chat
from core.generation_prompts import relationship_prompt

@pytest.mark.parametrize('locale,opening,user_label',[
    ('zh-CN','你是一位资深的角色设定师','角色名：'),
    ('en','You are an expert character setting writer.','Character name:'),
    ('ja','あなたは熟練したキャラクター設定作家です。','キャラクター名：'),
])
def test_copied_persona_language_and_protected_source(monkeypatch,locale,opening,user_label):
    monkeypatch.setattr(app_module,'get_current_user_id',lambda:1)
    monkeypatch.setattr(app_module,'user_language',lambda *args:locale)
    monkeypatch.setattr(app_module,'character_language',lambda *args,**kwargs:'Español')
    def forbidden(*args,**kwargs):raise AssertionError('Copy must not call a model')
    monkeypatch.setattr(app_module,'call_openrouter',forbidden);monkeypatch.setattr(app_module,'call_gemini',forbidden)
    locked='[[LOCK]]\n原始内容 English {target}\n[[/LOCK]]'
    with app_module.app.test_request_context(json={'char_name':'Test name','source_ip':'Test series','prompt_only':True,'web_search':False,'existing_persona':locked}):
        result=app_module.generate_persona().json
    assert opening in result['prompt'];assert user_label in result['prompt']
    assert 'Español' in result['prompt'] and locked in result['prompt']
    assert '1800' in result['prompt'] or '1,800' in result['prompt']
    assert 'Language: English' not in result['prompt']
    assert '言語：日本語' not in result['prompt']
    assert '语言：中文' not in result['prompt']

@pytest.mark.parametrize('locale,start',[('zh-CN','根据角色设定'),('en','Using the character settings'),('ja','キャラクター設定に基づき')])
def test_relationship_copy_forward_reverse_languages(locale,start):
    records=[{'id':'b','name':'Beta','output_language':'en'},{'id':'c','name':'Gamma','output_language':'Français'}]
    raw={'原名':{'role':'旧角色 {name}','score':3,'description':'原始描述 English'}}
    normal=relationship_prompt('Alpha',records,raw,'normal',locale,'Español')
    reverse=relationship_prompt('Alpha',records,raw,'reverse',locale,'Español')
    assert normal.startswith(start) and 'Español' in normal
    assert 'output_language' in reverse and 'Français' in reverse
    assert '旧角色 {name}' in normal and '原始描述 English' in reverse


@pytest.mark.parametrize('locale,normal_unknown,reverse_unknown,allowed_normal,allowed_reverse', [
    (
        'zh-CN',
        '不认识的人不用写关系',
        '不认识的人不用写关系',
        '允许使用的人物（角色与用户）：',
        '允许使用的角色：',
    ),
    (
        'en',
        'Do not write a relationship for anyone they do not know.',
        'Do not write a relationship for anyone who does not know the target character.',
        'Allowed people (characters and the user):',
        'Allowed characters:',
    ),
    (
        'ja',
        '面識のない人物との関係は書かないでください。',
        '対象キャラクターと面識のない人物との関係は書かないでください。',
        '使用可能な人物（キャラクターとユーザー）：',
        '使用可能なキャラクター：',
    ),
])
def test_relationship_copy_allowed_and_unknown_instructions(
    locale, normal_unknown, reverse_unknown, allowed_normal, allowed_reverse
):
    normal_records = [{'name': '测试用户', 'type': 'user'}, {'name': 'Beta', 'type': 'character'}]
    reverse_records = [{'id': 'b', 'name': 'Beta', 'output_language': 'en'}]
    normal = relationship_prompt('Alpha', normal_records, {}, 'normal', locale, 'Español')
    reverse = relationship_prompt('Alpha', reverse_records, {}, 'reverse', locale, 'Español')
    assert normal_unknown in normal
    assert allowed_normal in normal
    assert '测试用户' in normal
    assert reverse_unknown in reverse
    assert allowed_reverse in reverse
