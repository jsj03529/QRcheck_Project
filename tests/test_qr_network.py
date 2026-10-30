from dataclasses import replace
from urllib.parse import urlsplit

from app import qr
from app.config import Settings
from tests.test_admin import setup


def test_qr_changes_address_without_restart_when_local_network_changes(monkeypatch):
    address=['10.0.0.11']
    monkeypatch.setattr(qr,'current_lan_ipv4',lambda:address[0])
    client,_=setup(public_base_url='http://192.168.0.10:8004',auto_local_address=True)
    first=client.get('/api/admin/qr').json()
    first_image=client.get('/api/admin/qr.svg').content
    address[0]='10.0.0.12'
    second=client.get('/api/admin/qr').json()
    second_image=client.get('/api/admin/qr.svg').content
    assert first['url'].startswith('http://10.0.0.11:8004/c?')
    assert second['url'].startswith('http://10.0.0.12:8004/c?')
    assert first_image != second_image
    assert urlsplit(first['url']).query == urlsplit(second['url']).query
    assert first['session']['id'] == second['session']['id']


def test_explicit_addresses_and_public_servers_are_preserved(monkeypatch):
    def unexpected_lookup():
        raise AssertionError('Fixed address must not be auto-detected')
    monkeypatch.setattr(qr,'current_lan_ipv4',unexpected_lookup)
    for base in ['https://attendance.example','http://attendance.example','http://8.8.8.8']:
        settings=Settings(dev_mode=True,auto_local_address=True,public_base_url=base)
        assert qr.phone_base_url(settings) == base
    fixed=Settings(dev_mode=True,auto_local_address=False,public_base_url='http://192.168.0.10:8004')
    assert qr.phone_base_url(fixed) == fixed.public_base_url
    assert qr.phone_base_url(replace(fixed,dev_mode=False,auto_local_address=True)) == fixed.public_base_url


def test_unavailable_network_never_returns_the_old_qr_address(monkeypatch):
    def disconnected():
        raise qr.LocalAddressUnavailable('컴퓨터의 네트워크 연결을 확인해 주세요.')
    monkeypatch.setattr(qr,'current_lan_ipv4',disconnected)
    client,_=setup(public_base_url='http://192.168.0.10:8004',auto_local_address=True)
    for path in ['/api/admin/qr','/api/admin/qr.svg']:
        response=client.get(path)
        assert response.status_code == 503
        assert '192.168.0.10' not in response.text
