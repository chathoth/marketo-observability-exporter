from marketo_exporter import collectors


def test_record_usage_sets_gauges():
    collectors.record_usage({"result": [{"date": "2026-07-16", "total": 42}]}, quota_total=50000)
    assert collectors.MARKETO_API_QUOTA_USED._value.get() == 42
    assert collectors.MARKETO_API_QUOTA_TOTAL._value.get() == 50000


def test_record_usage_handles_empty_result():
    collectors.record_usage({"result": []}, quota_total=50000)
    # should not raise - and should not touch the gauge from a prior call


def test_record_campaign_errors_increments_per_campaign():
    before = collectors.MARKETO_CAMPAIGN_ERRORS.labels(campaign_name="test-campaign-unique-1")._value.get()

    count = collectors.record_campaign_errors(
        {
            "result": [
                {"primaryAttributeValue": "test-campaign-unique-1"},
                {"primaryAttributeValue": "test-campaign-unique-1"},
                {"primaryAttributeValue": "test-campaign-unique-2"},
            ]
        }
    )

    assert count == 3
    assert collectors.MARKETO_CAMPAIGN_ERRORS.labels(campaign_name="test-campaign-unique-1")._value.get() == before + 2
    assert collectors.MARKETO_CAMPAIGN_ERRORS.labels(campaign_name="test-campaign-unique-2")._value.get() == 1


def test_record_bulk_export_status_sets_timestamp_only_when_completed():
    collectors.MARKETO_LAST_SUCCESSFUL_SYNC.set(0)

    collectors.record_bulk_export_status({"result": [{"exportId": "x", "status": "Processing"}]})
    assert collectors.MARKETO_LAST_SUCCESSFUL_SYNC._value.get() == 0

    collectors.record_bulk_export_status({"result": [{"exportId": "x", "status": "Completed"}]})
    assert collectors.MARKETO_LAST_SUCCESSFUL_SYNC._value.get() > 0
