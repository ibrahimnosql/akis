"""Send real multipart uploads to the Akis fixture on loopback."""
import http.client
import sys

port = int(sys.argv[1])
boundary = b'Akis.Boundary'
start = b'--' + boundary + b'\r\n'
finish = b'\r\n--' + boundary + b'--\r\n'
media = 'multipart/form-data; boundary=Akis.Boundary'


def field(name):
    return start + b'Content-Disposition: form-data; name="' + name + b'"\r\n\r\n'


def upload(body, content_type=media):
    with Connection() as conn:
        headers = {'Connection': 'close'}
        if content_type is not None:
            headers['Content-Type'] = content_type
        conn.request('POST', '/upload', body, headers)
        res = conn.getresponse()
        return res.status, res.getheaders(), res.read()


class Connection(http.client.HTTPConnection):
    def __init__(self):
        super().__init__('127.0.0.1', port, timeout=3)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


file = (start + b'content-disposition: Form-Data; filename="semi;\\"quoted.bin"; NAME="file"\r\n'
        b'Content-Type: application/x-sample\r\n\r\n')
payload = b'\x00\xffsame--Akis.Boundary\r\n--Akis.Boundary-extra\r\n--Akis.Boundary--extra\r\nlast\r\n'
body = file + payload + b'\r\n' + field(b'note') + finish
status, headers, actual = upload(body, 'Multipart/Form-Data; BOUNDARY="Akis.Boundary"')
assert (status, actual) == (200, payload), (status, actual)
assert dict(headers)['X-Filename'] == 'semi;"quoted.bin', headers
assert dict(headers)['X-Part-Type'] == 'application/x-sample', headers

bad_uploads = [
    (body, None),
    (body, 'text/plain; boundary=Akis.Boundary'),
    (body, 'multipart/form-data; boundary=""'),
    (body, 'multipart/form-data; boundary="' + 'a' * 71 + '"'),
    (body, media + '; Boundary=another'),
    (body[:-len(finish)], media),
    (start + b'Content-Disposition: form-data; filename="file.bin"\r\n\r\na' + finish, media),
    (start + b'Content-Disposition: form-data; name="file"; NAME="other"\r\n\r\na' + finish, media),
    (start + b'Content-Disposition: form-data; name="file\r\n\r\na' + finish, media),
    (start + b'Content-Disposition: form-data; name="file"\r\nX-Large: ' + b'x' * 8192 + b'\r\n\r\na' + finish, media),
    (b'\r\n'.join([field(b'x')] * 129) + finish, media),
]
for i, (invalid, content_type) in enumerate(bad_uploads, 1):
    status, _, response = upload(invalid, content_type)
    assert status == 400 and b'"error"' in response, (i, status, response)

# A failed upload must not poison the next request, and no final CRLF is needed at EOF.
status, _, actual = upload(body[:-2])
assert (status, actual) == (200, payload), (status, actual)
print('Akis multipart binary round-trip and 11 malformed or over-limit uploads passed')
