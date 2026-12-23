/**
 * Optional Native Bixby Capsule action (SendToOpenClaw.js)
 * Sends a voice-transcribed architecture prompt to the OpenClaw webhook server.
 */

var http = require('http');
var config = require('config');
var console = require('console');

module.exports.function = function sendToOpenClaw(prompt, projectKey, updateLatest) {
  var endpoint = config.get('openclaw.webhookUrl');
  var secret = config.get('openclaw.webhookSecret');

  var payload = {
    prompt: prompt,
    update_latest: Boolean(updateLatest),
  };
  if (projectKey) {
    payload.project_key = projectKey;
  }

  var options = {
    format: 'json',
    headers: {
      'Content-Type': 'application/json',
      'Authorization': 'Bearer ' + secret,
    },
  };

  console.log('Sending prompt to OpenClaw:', endpoint);
  var response = http.postUrl(endpoint, payload, options);

  return {
    spokenResponse: response.spoken_response || 'Architecture spec updated in Notion.',
    version: response.version || 1,
    auditGapCount: response.audit_gap_count || 0,
    notionUrl: (response.publish && response.publish.url) || '',
  };
};
